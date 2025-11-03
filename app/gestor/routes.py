# Arquivo: app/gestor/routes.py

from . import bp
from flask import render_template, redirect, url_for, flash, request, current_app, jsonify
from flask_login import login_required, current_user
from app.models import (
    Usuario, Paciente, Consulta, Documento, Configuracao,
    Tarefa, BibliotecaConteudo, LogUso, LogAcessoPaciente,
    SolicitacaoCorrecao
)
from app.extensions import db
from app.decorators import admin_required
from app.services.video_gateway import VideoGateway # Garanta que está importado
from app.utils import is_servico_aberto
import logging # Adicionado para logging na função finalizar_atendimento

import datetime
import uuid
from sqlalchemy import func, exc
import csv
import io
import json

# Configuração básica do logging (pode ser configurado de forma mais robusta no __init__.py)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Dicionário em memória para guardar o estado de cada teste de chatbot.
user_chat_states = {}

@bp.route('/dashboard')
@login_required
def dashboard():
    status_aberto, mensagem_status = is_servico_aberto(current_user.prefeitura_id)
    status_operacional = {'aberto': status_aberto, 'mensagem': mensagem_status}

    if current_user.role == 'GESTOR':
        usuarios = Usuario.query.filter_by(prefeitura_id=current_user.prefeitura_id).order_by(Usuario.nome_completo).all()
        return render_template('gestor/dashboard.html', usuarios=usuarios, status_operacional=status_operacional)
    else:
        # Lógica do Profissional
        fila_acolhimento = Paciente.query.filter_by(prefeitura_id=current_user.prefeitura_id, status='AGUARDANDO_ACOLHIMENTO').all()
        fila_medica = Paciente.query.filter_by(prefeitura_id=current_user.prefeitura_id, status='AGUARDANDO_MEDICO').all()
        em_atendimento = Consulta.query.filter_by(prefeitura_id=current_user.prefeitura_id, profissional_id=current_user.id, status='INICIADA').first()
        hoje = datetime.date.today()
        inicio_dia = datetime.datetime.combine(hoje, datetime.time.min)
        fim_dia = datetime.datetime.combine(hoje, datetime.time.max)
        atendimentos_dia = Consulta.query.filter(
            Consulta.prefeitura_id == current_user.prefeitura_id,
            Consulta.profissional_id == current_user.id,
            Consulta.status.in_(['FINALIZADA', 'TRANSFERIDO']),
            Consulta.data_fim.between(inicio_dia, fim_dia)
        ).order_by(Consulta.data_fim.desc()).limit(5).all()
        agenda_do_dia = Consulta.query.filter(
            Consulta.prefeitura_id == current_user.prefeitura_id,
            Consulta.profissional_id == current_user.id,
            Consulta.tipo == 'ELETIVA',
            Consulta.status == 'AGENDADA',
            Consulta.data_inicio.between(inicio_dia, fim_dia)
        ).order_by(Consulta.data_inicio.asc()).all()
        tarefas_pendentes = Tarefa.query.filter_by(
            prefeitura_id=current_user.prefeitura_id,
            atribuido_para_id=current_user.id,
            status='PENDENTE'
        ).order_by(Tarefa.data_criacao.asc()).all()
        outros_profissionais = Usuario.query.filter(
            Usuario.prefeitura_id == current_user.prefeitura_id,
            Usuario.id != current_user.id,
            Usuario.role == 'PROFISSIONAL_SAUDE'
        ).order_by(Usuario.nome_completo).all()

        return render_template(
            'profissional/dashboard.html',
            fila_acolhimento=fila_acolhimento,
            fila_medica=fila_medica,
            em_atendimento=em_atendimento,
            atendimentos_dia=atendimentos_dia,
            agenda_do_dia=agenda_do_dia,
            tarefas_pendentes=tarefas_pendentes,
            outros_profissionais=outros_profissionais,
            status_operacional=status_operacional
        )

# --- ROTA DA SALA DE ATENDIMENTO CORRIGIDA ---
@bp.route('/atendimento/sala/<int:consulta_id>')
@login_required
def sala_atendimento(consulta_id):
    consulta = Consulta.query.filter_by(
        id=consulta_id,
        prefeitura_id=current_user.prefeitura_id,
        profissional_id=current_user.id,
        status='INICIADA'
    ).first_or_404()

    video_service = VideoGateway(current_app.config)
    # Define uma identidade única para o profissional de saúde
    identidade_profissional = f"prof_{current_user.id}"
    # Passa a identidade como segundo argumento
    dados_da_sala = video_service.criar_sala_teleconsulta(consulta.id, identidade_profissional)

    # Verifica se a criação da sala no Chime falhou
    if dados_da_sala is None:
        flash('Erro ao inicializar a sala de vídeo. Verifique as configurações da AWS ou os logs.', 'danger')
        return redirect(url_for('gestor.dashboard'))


    return render_template('profissional/sala_atendimento.html', consulta=consulta, dados_sala=dados_da_sala)

@bp.route('/atendimento/iniciar/<int:paciente_id>/<string:tipo_atendimento>', methods=['POST'])
@login_required
def iniciar_atendimento(paciente_id, tipo_atendimento):
    atendimento_existente = Consulta.query.filter_by(prefeitura_id=current_user.prefeitura_id, profissional_id=current_user.id, status='INICIADA').first()
    if atendimento_existente:
        flash('Você já possui um atendimento em andamento. Finalize-o antes de chamar um novo paciente.', 'warning')
        return redirect(url_for('gestor.dashboard'))
    paciente = Paciente.query.filter_by(id=paciente_id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    paciente.status = 'EM_ATENDIMENTO'
    nova_consulta = Consulta(
        prefeitura_id=current_user.prefeitura_id,
        uuid=str(uuid.uuid4()),
        paciente_id=paciente.id,
        profissional_id=current_user.id,
        status='INICIADA',
        tipo=tipo_atendimento,
        data_inicio=datetime.datetime.utcnow()
    )
    db.session.add(nova_consulta)
    log_uso = LogUso(
        prefeitura_id=current_user.prefeitura_id,
        event_type='CONSULTA_INICIADA',
        unit='consulta',
        related_usuario_id=current_user.id
    )
    db.session.add(log_uso)
    log_acesso = LogAcessoPaciente(
        prefeitura_id=current_user.prefeitura_id,
        usuario_id=current_user.id,
        paciente_id=paciente.id,
        acao=f"INICIOU_ATENDIMENTO ({tipo_atendimento})"
    )
    db.session.add(log_acesso)
    db.session.commit()
    log_uso.related_consulta_id = nova_consulta.id
    log_acesso.consulta_id = nova_consulta.id
    db.session.commit()
    flash(f'Atendimento com {paciente.nome_completo} iniciado.', 'success')
    return redirect(url_for('.sala_atendimento', consulta_id=nova_consulta.id))

@bp.route('/atendimento/finalizar/<int:consulta_id>', methods=['POST'])
@login_required
def finalizar_atendimento(consulta_id):
    consulta = Consulta.query.filter_by(id=consulta_id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if consulta.profissional_id != current_user.id:
        flash('Você não tem permissão para finalizar este atendimento.', 'danger')
        return redirect(url_for('gestor.dashboard'))

    # --- LÓGICA CHIME ADICIONADA ---
    # Tenta encerrar a reunião no Chime antes de atualizar o banco
    video_service = VideoGateway(current_app.config)
    meeting_id = None
    try:
        # Precisamos recriar/obter os dados da meeting para pegar o MeetingId
        # Passamos uma identidade temporária, não importa qual aqui.
        dados_sala = video_service.criar_sala_teleconsulta(consulta.id, f"encerra_{current_user.id}")
        if dados_sala and 'Meeting' in dados_sala and 'MeetingId' in dados_sala['Meeting']:
            meeting_id = dados_sala['Meeting']['MeetingId']
            if not video_service.encerrar_sala_teleconsulta(meeting_id):
                # Se falhar ao encerrar, loga mas continua o processo no banco
                logger.warning(f"Falha ao tentar encerrar a Meeting Chime {meeting_id} para a consulta {consulta_id}. Verifique os logs da AWS.")
        else:
            logger.warning(f"Não foi possível obter o MeetingId para a consulta {consulta_id} ao finalizar.")
    except Exception as e:
        logger.error(f"Erro ao tentar obter/encerrar Meeting Chime durante finalização: {e}")
    # --- FIM DA LÓGICA CHIME ---


    consulta.status = 'FINALIZADA'
    consulta.data_fim = datetime.datetime.utcnow()
    consulta.resumo_atendimento = request.form.get('resumo_atendimento', 'Atendimento finalizado.')

    paciente = Paciente.query.get(consulta.paciente_id)
    # Alterado para voltar para AGUARDANDO_ACOLHIMENTO por padrão após finalizar
    paciente.status = 'AGUARDANDO_ACOLHIMENTO'

    # Lógica de anexar documento permanece igual
    documento_link = request.form.get('documento_link')
    if documento_link:
        novo_documento = Documento(
            prefeitura_id=current_user.prefeitura_id,
            consulta_id=consulta.id,
            tipo='DOCUMENTO_EXTERNO', # Ajuste o tipo conforme necessário
            conteudo=documento_link
        )
        db.session.add(novo_documento)
        flash('Link do documento anexado com sucesso.', 'info')


    db.session.commit()
    flash(f'Atendimento com {paciente.nome_completo} finalizado com sucesso.', 'success')
    return redirect(url_for('gestor.dashboard'))

@bp.route('/atendimento/transferir/<int:consulta_id>', methods=['POST'])
@login_required
def transferir_para_medico(consulta_id):
    consulta = Consulta.query.filter_by(id=consulta_id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if consulta.profissional_id != current_user.id:
        flash('Acesso negado.', 'danger')
        return redirect(url_for('gestor.dashboard'))
    consulta.status = 'TRANSFERIDO'
    consulta.data_fim = datetime.datetime.utcnow()
    consulta.resumo_atendimento = request.form.get('motivo_transferencia', 'Transferido para avaliação médica.')
    paciente = Paciente.query.get(consulta.paciente_id)
    paciente.status = 'AGUARDANDO_MEDICO'
    db.session.commit()
    flash(f'Paciente {paciente.nome_completo} transferido para a fila médica.', 'info')
    return redirect(url_for('gestor.dashboard'))

@bp.route('/atendimento/iniciar_agendado/<int:consulta_id>', methods=['POST'])
@login_required
def iniciar_atendimento_agendado(consulta_id):
    atendimento_existente = Consulta.query.filter_by(prefeitura_id=current_user.prefeitura_id, profissional_id=current_user.id, status='INICIADA').first()
    if atendimento_existente:
        flash('Você já possui um atendimento em andamento. Finalize-o antes de iniciar um agendado.', 'warning')
        return redirect(url_for('gestor.dashboard'))
    consulta = Consulta.query.filter_by(id=consulta_id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if consulta.profissional_id != current_user.id or consulta.status != 'AGENDADA':
        flash('Não foi possível iniciar este atendimento.', 'danger')
        return redirect(url_for('gestor.dashboard'))
    consulta.status = 'INICIADA'
    paciente = Paciente.query.get(consulta.paciente_id)
    paciente.status = 'EM_ATENDIMENTO'
    log_uso = LogUso(
        prefeitura_id=current_user.prefeitura_id,
        event_type='CONSULTA_AGENDADA_INICIADA',
        unit='consulta',
        related_consulta_id=consulta.id,
        related_usuario_id=current_user.id
    )
    db.session.add(log_uso)
    log_acesso = LogAcessoPaciente(
        prefeitura_id=current_user.prefeitura_id,
        usuario_id=current_user.id,
        paciente_id=paciente.id,
        consulta_id=consulta.id,
        acao="INICIOU_ATENDIMENTO_AGENDADO"
    )
    db.session.add(log_acesso)
    db.session.commit()
    flash(f'Atendimento agendado com {paciente.nome_completo} foi iniciado.', 'success')
    return redirect(url_for('.sala_atendimento', consulta_id=consulta.id))

@bp.route('/usuarios/novo', methods=['GET', 'POST'])
@login_required
@admin_required
def criar_usuario():
    if request.method == 'POST':
        nome = request.form.get('nome_completo')
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role')

        novo_usuario = Usuario(
            prefeitura_id=current_user.prefeitura_id,
            nome_completo=nome,
            email=email,
            role=role
        )
        novo_usuario.set_password(password)
        db.session.add(novo_usuario)

        try:
            db.session.commit()
            flash('Usuário criado com sucesso!', 'success')
            return redirect(url_for('gestor.dashboard'))
        except exc.IntegrityError:
            db.session.rollback()
            flash('Erro: Este e-mail já está em uso nesta prefeitura.', 'danger')
            return redirect(url_for('gestor.criar_usuario'))

    return render_template('gestor/form_usuario.html', titulo='Criar Novo Usuário')

@bp.route('/usuarios/<int:id>/editar', methods=['GET', 'POST'])
@login_required
@admin_required
def editar_usuario(id):
    usuario = Usuario.query.filter_by(id=id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if request.method == 'POST':
        usuario.nome_completo = request.form.get('nome_completo')
        usuario.email = request.form.get('email')
        usuario.role = request.form.get('role')
        password = request.form.get('password')
        if password:
            usuario.set_password(password)
        db.session.commit()
        flash('Usuário atualizado com sucesso!', 'success')
        return redirect(url_for('gestor.dashboard'))
    return render_template('gestor/form_usuario.html', titulo='Editar Usuário', usuario=usuario)

@bp.route('/usuarios/<int:id>/toggle_active', methods=['POST'])
@login_required
@admin_required
def toggle_active_usuario(id):
    usuario = Usuario.query.filter_by(id=id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if usuario.id == current_user.id:
        flash('Você não pode desativar a si mesmo.', 'danger')
        return redirect(url_for('gestor.dashboard'))
    usuario.is_active = not usuario.is_active
    db.session.commit()
    status = "ativado" if usuario.is_active else "desativado"
    flash(f'Usuário {usuario.nome_completo} foi {status}.', 'info')
    return redirect(url_for('gestor.dashboard'))

@bp.route('/configuracoes', methods=['GET', 'POST'])
@login_required
@admin_required
def gerenciar_configuracoes():
    if request.method == 'POST':
        for chave, valor in request.form.items():
            config = Configuracao.query.filter_by(chave=chave, prefeitura_id=current_user.prefeitura_id).first()
            if config:
                config.valor = valor
            else:
                config = Configuracao(
                    prefeitura_id=current_user.prefeitura_id,
                    chave=chave,
                    valor=valor
                )
                db.session.add(config)
        db.session.commit()
        flash('Configurações salvas com sucesso!', 'success')
        return redirect(url_for('gestor.gerenciar_configuracoes'))
    configs_query = Configuracao.query.filter_by(prefeitura_id=current_user.prefeitura_id).all()
    configs = {c.chave: c.valor for c in configs_query}
    return render_template('gestor/configuracoes.html', configs=configs)

@bp.route('/tarefas/nova', methods=['POST'])
@login_required
def criar_tarefa():
    if current_user.role != 'PROFISSIONAL_SAUDE':
        flash('Funcionalidade disponível apenas para profissionais de saúde.', 'warning')
        return redirect(url_for('gestor.dashboard'))
    titulo_tarefa = request.form.get('titulo_tarefa')
    if titulo_tarefa:
        nova_tarefa = Tarefa(
            prefeitura_id=current_user.prefeitura_id,
            titulo=titulo_tarefa,
            criado_por_id=current_user.id,
            atribuido_para_id=current_user.id
        )
        db.session.add(nova_tarefa)
        db.session.commit()
        flash('Nova tarefa pessoal adicionada.', 'success')
    else:
        flash('O título da tarefa não pode estar vazio.', 'danger')
    return redirect(url_for('gestor.dashboard'))

@bp.route('/tarefas/delegar', methods=['POST'])
@login_required
def delegar_tarefa():
    if current_user.role != 'PROFISSIONAL_SAUDE':
        flash('Funcionalidade disponível apenas para profissionais de saúde.', 'warning')
        return redirect(url_for('gestor.dashboard'))
    titulo = request.form.get('titulo_delegado')
    atribuido_id = request.form.get('atribuido_para_id')
    if titulo and atribuido_id:
        nova_tarefa_delegada = Tarefa(
            prefeitura_id=current_user.prefeitura_id,
            titulo=titulo,
            criado_por_id=current_user.id,
            atribuido_para_id=atribuido_id
        )
        db.session.add(nova_tarefa_delegada)
        db.session.commit()
        flash('Tarefa delegada com sucesso!', 'success')
    else:
        flash('Título e destinatário são obrigatórios para delegar uma tarefa.', 'danger')
    return redirect(url_for('gestor.dashboard'))

@bp.route('/tarefas/<int:tarefa_id>/concluir', methods=['POST'])
@login_required
def concluir_tarefa(tarefa_id):
    tarefa = Tarefa.query.filter_by(id=tarefa_id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if tarefa.atribuido_para_id != current_user.id:
        flash('Acesso negado. Esta tarefa não está atribuída a você.', 'danger')
        return redirect(url_for('gestor.dashboard'))
    tarefa.status = 'CONCLUIDA'
    tarefa.data_conclusao = datetime.datetime.utcnow()
    db.session.commit()
    flash('Tarefa concluída!', 'info')
    return redirect(url_for('gestor.dashboard'))

@bp.route('/chatbot/editor')
@login_required
@admin_required
def editor_chatbot():
    return render_template('gestor/chatbot_editor_v2.html')

@bp.route('/chatbot/tester')
@login_required
@admin_required
def chatbot_tester():
    return render_template('gestor/chatbot_tester_v2.html')

@bp.route('/api/chatbot_flow', methods=['GET', 'POST'])
@login_required
@admin_required
def api_chatbot_flow():
    config_fluxo = Configuracao.query.filter_by(
        chave='CHATBOT_FLOW_JSON',
        prefeitura_id=current_user.prefeitura_id
    ).first()

    if request.method == 'GET':
        if config_fluxo and config_fluxo.valor:
            try:
                return jsonify(json.loads(config_fluxo.valor))
            except json.JSONDecodeError:
                return jsonify({"error": "Fluxo de chatbot corrompido no banco de dados."}), 500
        else:
            from app.commands import get_default_flow
            return jsonify(get_default_flow())

    elif request.method == 'POST':
        new_flow_data = request.json
        if not new_flow_data:
            return jsonify({"error": "Nenhum dado recebido."}), 400

        flow_json_str = json.dumps(new_flow_data, indent=2, ensure_ascii=False)

        if config_fluxo:
            config_fluxo.valor = flow_json_str
        else:
            config_fluxo = Configuracao(
                prefeitura_id=current_user.prefeitura_id,
                chave='CHATBOT_FLOW_JSON',
                valor=flow_json_str,
                descricao='Definição do fluxo do chatbot em formato JSON (Novo Editor Visual).'
            )
            db.session.add(config_fluxo)

        try:
            db.session.commit()
            return jsonify({"message": "Fluxo salvo com sucesso!"})
        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erro ao salvar fluxo do chatbot: {e}")
            return jsonify({"error": f"Erro ao salvar o fluxo no banco de dados: {e}"}), 500

@bp.route('/api/chatbot_test', methods=['POST'])
@login_required
@admin_required
def api_chatbot_test():
    config_fluxo = Configuracao.query.filter_by(
        chave='CHATBOT_FLOW_JSON',
        prefeitura_id=current_user.prefeitura_id
    ).first()

    if config_fluxo and config_fluxo.valor:
        try:
            flow = json.loads(config_fluxo.valor)
        except json.JSONDecodeError:
             return jsonify({'reply': 'ERRO: O fluxo salvo no banco de dados está corrompido.'})
    else:
        from app.commands import get_default_flow
        flow = get_default_flow()

    data = request.json
    session_id = data.get('session_id')
    user_message = data.get('message', '').strip().lower()

    current_node_id = user_chat_states.get(session_id)
    if not current_node_id or user_message == 'start_conversation':
        current_node_id = flow.get('start_node')

    current_node = flow['nodes'].get(current_node_id)

    if not current_node:
        user_chat_states.pop(session_id, None)
        return jsonify({'reply': 'Ocorreu um erro no fluxo. A conversa foi reiniciada.'})

    next_node_id = None
    if user_message == 'start_conversation':
        next_node_id = current_node_id
    elif current_node['type'] == 'question_options':
        found_option = next((opt for opt in current_node.get('options', []) if opt['text'].lower() == user_message), None)
        if found_option:
            next_node_id = found_option.get('next_node')
        else:
            return jsonify({
                'reply': 'Opção inválida. Por favor, escolha uma das opções abaixo.',
                'options': [opt['text'] for opt in current_node.get('options', [])]
            })
    elif current_node['type'] in ['question_open', 'message']:
        next_node_id = current_node.get('next_node')

    response = {}
    if next_node_id and flow['nodes'].get(next_node_id):
        next_node = flow['nodes'].get(next_node_id)
        response['reply'] = next_node['text']
        if next_node['type'] == 'question_options':
            response['options'] = [opt['text'] for opt in next_node.get('options', [])]
        user_chat_states[session_id] = next_node_id
    else:
        response['reply'] = 'Obrigado! A conversa terminou.'
        user_chat_states.pop(session_id, None)

    return jsonify(response)

@bp.route('/agendamento/novo', methods=['GET'])
@login_required
@admin_required
def agendar_consulta_form():
    pacientes = Paciente.query.filter_by(prefeitura_id=current_user.prefeitura_id).order_by(Paciente.nome_completo).all()
    profissionais = Usuario.query.filter_by(prefeitura_id=current_user.prefeitura_id, role='PROFISSIONAL_SAUDE').order_by(Usuario.nome_completo).all()
    return render_template('gestor/agendamento_form.html', pacientes=pacientes, profissionais=profissionais)

@bp.route('/agendamento/novo', methods=['POST'])
@login_required
@admin_required
def agendar_consulta_submit():
    paciente_id = request.form.get('paciente_id')
    profissional_id = request.form.get('profissional_id')
    data_inicio_str = request.form.get('data_inicio')
    data_inicio = datetime.datetime.fromisoformat(data_inicio_str)
    nova_consulta_agendada = Consulta(
        prefeitura_id=current_user.prefeitura_id,
        uuid=str(uuid.uuid4()),
        paciente_id=paciente_id,
        profissional_id=profissional_id,
        status='AGENDADA',
        tipo='ELETIVA',
        data_inicio=data_inicio
    )
    db.session.add(nova_consulta_agendada)
    db.session.commit()
    flash('Consulta eletiva agendada com sucesso!', 'success')
    return redirect(url_for('gestor.dashboard'))

@bp.route('/biblioteca', methods=['GET'])
@login_required
@admin_required
def biblioteca_index():
    conteudos = BibliotecaConteudo.query.filter_by(prefeitura_id=current_user.prefeitura_id).order_by(BibliotecaConteudo.titulo).all()
    return render_template('gestor/biblioteca/index.html', conteudos=conteudos)

@bp.route('/biblioteca/novo', methods=['GET', 'POST'])
@login_required
@admin_required
def biblioteca_novo():
    if request.method == 'POST':
        novo_conteudo = BibliotecaConteudo(
            prefeitura_id=current_user.prefeitura_id,
            titulo=request.form.get('titulo'),
            conteudo_texto=request.form.get('conteudo_texto'),
            url_video=request.form.get('url_video'),
            url_imagem=request.form.get('url_imagem'),
            palavras_chave=request.form.get('palavras_chave')
        )
        db.session.add(novo_conteudo)
        db.session.commit()
        flash('Novo conteúdo adicionado à biblioteca com sucesso!', 'success')
        return redirect(url_for('gestor.biblioteca_index'))
    return render_template('gestor/biblioteca/form.html', titulo="Adicionar Novo Conteúdo")

@bp.route('/biblioteca/<int:id>/editar', methods=['GET', 'POST'])
@login_required
@admin_required
def biblioteca_editar(id):
    conteudo = BibliotecaConteudo.query.filter_by(id=id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if request.method == 'POST':
        conteudo.titulo = request.form.get('titulo')
        conteudo.conteudo_texto = request.form.get('conteudo_texto')
        conteudo.url_video = request.form.get('url_video')
        conteudo.url_imagem = request.form.get('url_imagem')
        conteudo.palavras_chave = request.form.get('palavras_chave')
        db.session.commit()
        flash('Conteúdo atualizado com sucesso!', 'success')
        return redirect(url_for('gestor.biblioteca_index'))
    return render_template('gestor/biblioteca/form.html', titulo="Editar Conteúdo", conteudo=conteudo)

@bp.route('/biblioteca/<int:id>/apagar', methods=['POST'])
@login_required
@admin_required
def biblioteca_apagar(id):
    conteudo = BibliotecaConteudo.query.filter_by(id=id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    db.session.delete(conteudo)
    db.session.commit()
    flash('Conteúdo removido da biblioteca com sucesso.', 'info')
    return redirect(url_for('gestor.biblioteca_index'))

@bp.route('/painel_uso')
@login_required
@admin_required
def painel_uso():
    hoje = datetime.date.today()
    inicio_mes = hoje.replace(day=1)
    dados_de_uso = db.session.query(
        LogUso.event_type,
        func.count(LogUso.id)
    ).filter(
        LogUso.prefeitura_id == current_user.prefeitura_id,
        LogUso.timestamp >= inicio_mes
    ).group_by(
        LogUso.event_type
    ).all()
    resumo_uso = {
        'CONSULTA_INICIADA': 0,
        'CONSULTA_AGENDADA_INICIADA': 0,
        'DOCUMENTO_EMITIDO': 0
    }
    for event_type, count in dados_de_uso:
        if event_type in resumo_uso:
            resumo_uso[event_type] = count
    resumo_uso['TOTAL_CONSULTAS'] = resumo_uso['CONSULTA_INICIADA'] + resumo_uso['CONSULTA_AGENDADA_INICIADA']
    return render_template('gestor/painel_uso.html', resumo=resumo_uso, mes_atual=hoje.strftime('%B de %Y'))

@bp.route('/solicitacoes_correcao')
@login_required
@admin_required
def solicitacoes_correcao():
    solicitacoes = SolicitacaoCorrecao.query.filter_by(
        prefeitura_id=current_user.prefeitura_id,
        status='PENDENTE'
    ).order_by(SolicitacaoCorrecao.timestamp.asc()).all()
    return render_template('gestor/solicitacoes_correcao.html', solicitacoes=solicitacoes)

@bp.route('/solicitacoes-correcao/<int:solicitacao_id>/aprovar', methods=['POST'])
@login_required
@admin_required
def aprovar_correcao(solicitacao_id):
    solicitacao = SolicitacaoCorrecao.query.filter_by(id=solicitacao_id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if solicitacao.status != 'PENDENTE':
        flash('Esta solicitação já foi analisada.', 'warning')
        return redirect(url_for('.solicitacoes_correcao'))
    paciente = Paciente.query.get(solicitacao.paciente_id)
    campo_a_corrigir = solicitacao.campo
    novo_valor = solicitacao.justificativa
    if hasattr(paciente, campo_a_corrigir):
        setattr(paciente, campo_a_corrigir, novo_valor)
    solicitacao.status = 'APROVADO'
    solicitacao.analisado_por_id = current_user.id
    solicitacao.data_analise = datetime.datetime.utcnow()
    solicitacao.resposta_gestor = 'Aprovado e alterado no sistema.'
    db.session.commit()
    flash(f'Solicitação para o paciente {paciente.nome_completo} aprovada com sucesso!', 'success')
    return redirect(url_for('.solicitacoes_correcao'))

@bp.route('/solicitacoes-correcao/<int:solicitacao_id>/rejeitar', methods=['POST'])
@login_required
@admin_required
def rejeitar_correcao(solicitacao_id):
    solicitacao = SolicitacaoCorrecao.query.filter_by(id=solicitacao_id, prefeitura_id=current_user.prefeitura_id).first_or_404()
    if solicitacao.status != 'PENDENTE':
        flash('Esta solicitação já foi analisada.', 'warning')
        return redirect(url_for('.solicitacoes_correcao'))
    resposta = request.form.get('resposta_gestor')
    if not resposta:
        flash('O motivo da rejeição é obrigatório.', 'danger')
        return redirect(url_for('.solicitacoes_correcao'))
    solicitacao.status = 'REJEITADO'
    solicitacao.analisado_por_id = current_user.id
    solicitacao.data_analise = datetime.datetime.utcnow()
    solicitacao.resposta_gestor = resposta
    db.session.commit()
    flash('Solicitação rejeitada com sucesso.', 'info')
    return redirect(url_for('.solicitacoes_correcao'))

@bp.route('/relatorio-esus')
@login_required
@admin_required
def relatorio_esus():
    data_inicio_str = request.args.get('data_inicio')
    data_fim_str = request.args.get('data_fim')
    atendimentos = []
    if data_inicio_str and data_fim_str:
        try:
            data_inicio = datetime.datetime.strptime(data_inicio_str, '%Y-%m-%d').date()
            data_fim = datetime.datetime.strptime(data_fim_str, '%Y-%m-%d').date()
            inicio_dia = datetime.datetime.combine(data_inicio, datetime.time.min)
            fim_dia = datetime.datetime.combine(data_fim, datetime.time.max)
            atendimentos = Consulta.query.filter(
                Consulta.prefeitura_id == current_user.prefeitura_id,
                Consulta.status.in_(['FINALIZADA', 'TRANSFERIDO']),
                Consulta.data_inicio.between(inicio_dia, fim_dia)
            ).order_by(Consulta.data_inicio.asc()).all()
        except ValueError:
            flash('Formato de data inválido. Use AAAA-MM-DD.', 'danger')
    return render_template('gestor/relatorio_esus.html', atendimentos=atendimentos)

@bp.route('/importar-pacientes', methods=['GET', 'POST'])
@login_required
@admin_required
def importar_pacientes_form():
    if request.method == 'POST':
        if 'csv_file' not in request.files:
            flash('Nenhum arquivo selecionado.', 'danger')
            return redirect(request.url)
        file = request.files['csv_file']
        if file.filename == '':
            flash('Nenhum arquivo selecionado.', 'danger')
            return redirect(request.url)
        if file and file.filename.endswith('.csv'):
            try:
                stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
                csv_reader = csv.DictReader(stream)
                pacientes_importados = 0
                erros = []
                for row in csv_reader:
                    # Limpa espaços em branco e remove caracteres não numéricos do CPF
                    cpf = ''.join(filter(str.isdigit, row.get('cpf', '').strip()))
                    if not cpf or len(cpf) != 11: # Validação básica do CPF
                        erros.append(f"Linha ignorada por CPF inválido ou ausente: {row}")
                        continue

                    # Limpa espaços do telefone
                    telefone = row.get('telefone_whatsapp', '').strip()
                    if not telefone:
                         erros.append(f"Linha ignorada por falta de telefone para CPF {cpf}: {row}")
                         continue

                    # Verifica se o paciente já existe com base no CPF
                    paciente_existente = Paciente.query.filter_by(
                        cpf=cpf,
                        prefeitura_id=current_user.prefeitura_id
                    ).first()

                    if not paciente_existente:
                        novo_paciente = Paciente(
                            prefeitura_id=current_user.prefeitura_id,
                            nome_completo=row.get('nome_completo', '').strip() or f"Paciente {cpf}", # Nome padrão se vazio
                            cpf=cpf,
                            cns=row.get('cns', '').strip() or None,
                            telefone_whatsapp=telefone
                        )
                        db.session.add(novo_paciente)
                        pacientes_importados += 1
                    else:
                        # Opcional: Atualizar dados do paciente existente?
                        # paciente_existente.nome_completo = row.get('nome_completo', '').strip() or paciente_existente.nome_completo
                        # paciente_existente.cns = row.get('cns', '').strip() or paciente_existente.cns
                        # paciente_existente.telefone_whatsapp = telefone or paciente_existente.telefone_whatsapp
                        # logger.info(f"Paciente com CPF {cpf} já existia. Dados podem ter sido atualizados.")
                        pass # Por enquanto, apenas ignora se já existe


                db.session.commit()
                flash(f'{pacientes_importados} novos pacientes foram importados com sucesso!', 'success')
                if erros:
                    flash(f'Ocorreram {len(erros)} erros ou linhas foram ignoradas (verifique o formato e CPFs/Telefones).', 'warning')
                    # Opcional: Logar os erros para análise posterior
                    for erro in erros:
                        logger.warning(f"Erro na importação CSV: {erro}")
                return redirect(url_for('.importar_pacientes_form'))
            except Exception as e:
                db.session.rollback()
                logger.error(f"Erro GERAL ao processar o arquivo CSV: {e}", exc_info=True)
                flash(f'Ocorreu um erro ao processar o arquivo: Verifique o formato, codificação (UTF-8) e se as colunas estão corretas. Detalhes: {e}', 'danger')
                return redirect(request.url)
        else:
            flash('Formato de arquivo inválido. Por favor, envie um arquivo .csv.', 'danger')
            return redirect(request.url)
    return render_template('gestor/importar_pacientes.html')