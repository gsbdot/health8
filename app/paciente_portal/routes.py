# app/paciente_portal/routes.py
from . import bp
from flask import render_template, request, flash, redirect, url_for, session, current_app, jsonify
from app.models import (
    Prefeitura, Paciente, MagicLink, Consulta, Documento, BiometriaFacial, TokenBiometria
)
from app.extensions import db
from app.services.messaging_gateway import MessagingGateway
from app.services.video_gateway import VideoGateway
from app.services.facial_recognition_gateway import FacialRecognitionGateway

import secrets
from datetime import datetime, timedelta
import base64
import re

@bp.route('/solicitar-link', methods=['GET', 'POST'])
def solicitar_link():
    if request.method == 'POST':
        subdominio = request.form.get('subdominio')
        cpf = re.sub(r'\D', '', request.form.get('cpf', ''))

        prefeitura = Prefeitura.query.filter_by(subdominio=subdominio).first()
        if not prefeitura:
            flash('Identificador da prefeitura inválido.', 'danger')
            return redirect(url_for('.solicitar_link'))

        paciente = Paciente.query.filter_by(cpf=cpf, prefeitura_id=prefeitura.id).first()
        if not paciente:
            telefone_temporario = f"temp_{cpf}"
            paciente = Paciente(
                prefeitura_id=prefeitura.id,
                cpf=cpf,
                nome_completo="Cidadão (Registo Pendente)",
                telefone_whatsapp=telefone_temporario,
                status='NOVO'
            )
            db.session.add(paciente)
            db.session.commit()
            flash('Registo de paciente iniciado.', 'info')
        
        token = secrets.token_urlsafe(32)
        expiracao = datetime.utcnow() + timedelta(minutes=15)
        link_magico = url_for('.validar_link', token=token, _external=True)

        novo_link = MagicLink(token=token, paciente_id=paciente.id, prefeitura_id=prefeitura.id, expira_em=expiracao)
        db.session.add(novo_link)
        db.session.commit()
        
        print(f"--- LINK DE ACESSO PARA PACIENTE (CPF: {cpf}) ---\n{link_magico}\n-------------------------------------------------")
        flash('Um link de acesso seguro foi gerado. Verifique o terminal para aceder.', 'success')

        return redirect(url_for('.solicitar_link'))

    return render_template('solicitar_link.html')

@bp.route('/validar-link/<token>')
def validar_link(token):
    link = MagicLink.query.filter_by(token=token).first()
    
    if not link:
        flash('Este link de acesso não existe.', 'danger')
        return redirect(url_for('.solicitar_link'))
    if link.usado:
        flash('Este link de acesso já foi utilizado para concluir um registo/login e, por segurança, foi invalidado.', 'warning')
        return redirect(url_for('.solicitar_link'))
    if datetime.utcnow() > link.expira_em:
        flash('Este link de acesso expirou. Por favor, solicite um novo.', 'danger')
        return redirect(url_for('.solicitar_link'))
    
    bio_token_str = secrets.token_urlsafe(32)
    bio_token_exp = datetime.utcnow() + timedelta(minutes=5)
    novo_bio_token = TokenBiometria(token=bio_token_str, paciente_id=link.paciente_id, expira_em=bio_token_exp, magic_link_id=link.id)
    db.session.add(novo_bio_token)
    db.session.commit()

    biometria = BiometriaFacial.query.filter_by(paciente_id=link.paciente_id).first()
    if biometria:
        return redirect(url_for('.autenticar_biometria', bio_token=bio_token_str))
    else:
        return redirect(url_for('.registrar_biometria', bio_token=bio_token_str))

@bp.route('/biometria/registrar/<bio_token>', methods=['GET'])
def registrar_biometria(bio_token):
    token_valido = TokenBiometria.query.filter_by(token=bio_token, usado=False).first()
    if not token_valido or datetime.utcnow() > token_valido.expira_em:
        flash("Token de registo biométrico inválido ou expirado.", "danger")
        return redirect(url_for('.solicitar_link'))
    
    return render_template('biometria.html', action='registrar', api_url=url_for('.api_registrar_biometria', bio_token=bio_token))

@bp.route('/api/biometria/registrar/<bio_token>', methods=['POST'])
def api_registrar_biometria(bio_token):
    token_valido = TokenBiometria.query.filter_by(token=bio_token, usado=False).first()
    if not token_valido or datetime.utcnow() > token_valido.expira_em:
        return jsonify({'error': 'Token de registo biométrico inválido ou expirado.'}), 403

    paciente_id = token_valido.paciente_id
    data = request.json
    image_b64 = data.get('image')
    if not image_b64: return jsonify({'error': 'Nenhuma imagem recebida.'}), 400

    image_bytes = base64.b64decode(image_b64)
    rekognition_gw = FacialRecognitionGateway()
    face_id = rekognition_gw.registrar_novo_rosto(image_bytes)

    if face_id:
        paciente = Paciente.query.get(paciente_id)
        nova_biometria = BiometriaFacial(paciente_id=paciente_id, prefeitura_id=paciente.prefeitura_id, rekognition_face_id=face_id)
        paciente.status = 'AGUARDANDO_ACOLHIMENTO'
        
        token_valido.usado = True
        magic_link_original = MagicLink.query.get(token_valido.magic_link_id)
        if magic_link_original:
            magic_link_original.usado = True

        db.session.add(nova_biometria)
        db.session.commit()
        
        session.clear()
        session['paciente_id'] = paciente_id
        
        return jsonify({'message': 'Registo facial concluído!', 'redirect_url': url_for('.portal_chat')}), 200
    else:
        return jsonify({'error': 'Não foi possível detetar um rosto válido.'}), 400

@bp.route('/biometria/autenticar/<bio_token>', methods=['GET'])
def autenticar_biometria(bio_token):
    token_valido = TokenBiometria.query.filter_by(token=bio_token, usado=False).first()
    if not token_valido or datetime.utcnow() > token_valido.expira_em:
        flash("Token de autenticação biométrica inválido ou expirado.", "danger")
        return redirect(url_for('.solicitar_link'))
    
    return render_template('biometria.html', action='autenticar', api_url=url_for('.api_autenticar_biometria', bio_token=bio_token))

@bp.route('/api/biometria/autenticar/<bio_token>', methods=['POST'])
def api_autenticar_biometria(bio_token):
    token_valido = TokenBiometria.query.filter_by(token=bio_token, usado=False).first()
    if not token_valido or datetime.utcnow() > token_valido.expira_em:
        return jsonify({'error': 'Token de autenticação biométrica inválido ou expirado.'}), 403

    paciente_id_esperado = token_valido.paciente_id
    data = request.json
    image_b64 = data.get('image')
    if not image_b64: return jsonify({'error': 'Nenhuma imagem recebida.'}), 400

    image_bytes = base64.b64decode(image_b64)
    rekognition_gw = FacialRecognitionGateway()
    face_id_encontrado = rekognition_gw.autenticar_rosto(image_bytes)

    if face_id_encontrado:
        biometria = BiometriaFacial.query.filter_by(rekognition_face_id=face_id_encontrado).first()
        if biometria and biometria.paciente_id == paciente_id_esperado:
            token_valido.usado = True
            magic_link_original = MagicLink.query.get(token_valido.magic_link_id)
            if magic_link_original:
                magic_link_original.usado = True
            
            db.session.commit()
            session.clear()
            session['paciente_id'] = biometria.paciente_id
            return jsonify({'message': 'Autenticação bem-sucedida!', 'redirect_url': url_for('.portal_chat')}), 200

    return jsonify({'error': 'Rosto não reconhecido.'}), 403

@bp.route('/chat')
def portal_chat():
    if 'paciente_id' not in session: return redirect(url_for('.solicitar_link'))
    paciente = Paciente.query.get_or_404(session['paciente_id'])
    return render_template('chat_portal.html', paciente=paciente)

# --- ROTA DE STATUS DO PACIENTE CORRIGIDA ---
@bp.route('/api/paciente_status')
def api_paciente_status():
    if 'paciente_id' not in session:
        return jsonify({'error': 'Não autorizado'}), 401

    paciente = Paciente.query.get(session['paciente_id'])
    if not paciente:
        return jsonify({'error': 'Paciente não encontrado'}), 404

    # Lógica de posição na fila
    if paciente.status in ['AGUARDANDO_ACOLHIMENTO', 'AGUARDANDO_MEDICO']:
        pacientes_na_frente = Paciente.query.filter(
            Paciente.prefeitura_id == paciente.prefeitura_id,
            Paciente.status == paciente.status,
            Paciente.id < paciente.id
        ).count()
        paciente.posicao_fila = pacientes_na_frente + 1
    else:
        paciente.posicao_fila = None
    
    db.session.commit()

    data = {'status': paciente.status, 'posicao_fila': paciente.posicao_fila}

    # Gera o token de vídeo do Chime se o paciente estiver em atendimento
    if paciente.status == 'EM_ATENDIMENTO':
        consulta_ativa = Consulta.query.filter_by(paciente_id=paciente.id, status='INICIADA').first()
        if consulta_ativa:
            video_service = VideoGateway(current_app.config)
            # Define uma identidade única para o paciente
            identidade_paciente = f"paciente_{paciente.id}"
            # Passa a identidade como segundo argumento, corrigindo o erro
            dados_sala = video_service.criar_sala_teleconsulta(consulta_ativa.id, identidade_paciente)
            data['dados_sala'] = dados_sala
            
            # --- CORREÇÃO ADICIONADA ---
            # Envia o UUID da consulta para o frontend poder construir a URL da sala
            data['consulta_uuid'] = consulta_ativa.uuid
            # --- FIM DA CORREÇÃO ---

    # Busca documentos
    consultas_finalizadas = Consulta.query.filter(
        Consulta.paciente_id == paciente.id,
        Consulta.status == 'FINALIZADA'
    ).order_by(Consulta.data_fim.desc()).all()
    documentos_links = []
    for c in consultas_finalizadas:
        for doc in c.documentos:
            documentos_links.append({
                'tipo': doc.tipo.replace('_', ' ').title(),
                'conteudo': doc.conteudo,
                'data': c.data_fim.strftime('%d/%m/%Y às %H:%M')
            })
    data['documentos'] = documentos_links

    return jsonify(data)


@bp.route('/api/entrar_fila', methods=['POST'])
def api_entrar_fila():
    if 'paciente_id' not in session: return jsonify({'error': 'Não autorizado'}), 401
    paciente = Paciente.query.get(session['paciente_id'])
    if not paciente: return jsonify({'error': 'Paciente não encontrado'}), 404
    data = request.json
    tipo_fila = data.get('fila')
    if tipo_fila == 'ACOLHIMENTO_ENF': paciente.status = 'AGUARDANDO_ACOLHIMENTO'
    elif tipo_fila == 'CONSULTA_MEDICA': paciente.status = 'AGUARDANDO_MEDICO'
    else: return jsonify({'status': 'ERRO', 'message': 'Tipo de fila inválido.'}), 400
    db.session.commit()
    return jsonify({'status': 'OK', 'message': f'Você entrou na fila para {tipo_fila}.'})

# --- NOVA ROTA PARA A SALA DE VÍDEO (PEERJS) ---
@bp.route('/atendimento/sala/<uuid>')
def sala_video(uuid):
    paciente_id = session.get('paciente_id')
    if not paciente_id:
        flash('Sua sessão expirou. Por favor, acesse novamente.', 'warning')
        return redirect(url_for('.solicitar_link'))

    consulta = Consulta.query.filter_by(uuid=uuid, paciente_id=paciente_id).first_or_404()

    # Apenas consultas iniciadas podem ser acessadas
    if consulta.status != 'INICIADA':
        flash('Esta teleconsulta não está mais ativa.', 'info')
        return redirect(url_for('.portal_chat'))

    # Gera o ID do PeerJS para o profissional (que já está na sala esperando)
    peer_id_profissional = f"telemed-consulta-{consulta.uuid}"
    
    # Renderiza o template da sala de vídeo que implementei
    return render_template('sala_video.html', consulta=consulta, peer_id_profissional=peer_id_profissional)


@bp.route('/logout')
def logout():
    session.clear()
    flash('Você saiu do portal do paciente.', 'info')
    return redirect(url_for('.solicitar_link'))