# app/super_admin/routes.py

from . import bp
from flask import render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, current_user, login_required
from app.models import SuperAdmin, Prefeitura, Usuario, Configuracao
from app.extensions import db
from functools import wraps
from sqlalchemy.exc import IntegrityError
import json
from app.commands import get_default_flow

# Decorador para garantir que o utilizador é um SuperAdmin
def super_admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not isinstance(current_user, SuperAdmin):
            return redirect(url_for('super_admin.login'))
        return f(*args, **kwargs)
    return decorated_function

@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated and isinstance(current_user, SuperAdmin):
        return redirect(url_for('super_admin.dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        admin = SuperAdmin.query.filter_by(email=email).first()

        if admin and admin.check_password(password):
            login_user(admin)
            # Define uma variável de sessão para o user_loader saber que tipo de user é
            session['_user_type'] = 'super_admin'
            return redirect(url_for('super_admin.dashboard'))
        else:
            flash('Email ou senha inválidos.', 'danger')

    return render_template('super_admin/login.html')

@bp.route('/logout')
@login_required
def logout():
    logout_user()
    session.pop('_user_type', None)
    return redirect(url_for('super_admin.login'))

@bp.route('/dashboard')
@super_admin_required
def dashboard():
    prefeituras = Prefeitura.query.order_by(Prefeitura.nome_cidade).all()
    return render_template('super_admin/dashboard.html', prefeituras=prefeituras)

@bp.route('/prefeituras/nova', methods=['GET', 'POST'])
@super_admin_required
def nova_prefeitura():
    if request.method == 'POST':
        nome_cidade = request.form.get('nome_cidade')
        subdominio = request.form.get('subdominio')
        # Outros campos podem ser adicionados aqui

        if Prefeitura.query.filter_by(subdominio=subdominio).first():
            flash('Este subdomínio já está em uso.', 'danger')
        else:
            nova_pref = Prefeitura(nome_cidade=nome_cidade, subdominio=subdominio)
            db.session.add(nova_pref)
            db.session.commit()

            # --- IMPLEMENTAÇÃO DO ONBOARDING TURNKEY ---
            # 1. Configurar o fluxo do chatbot padrão
            chatbot_flow_config = Configuracao(
                prefeitura_id=nova_pref.id,
                chave='CHATBOT_FLOW_JSON',
                valor=json.dumps(get_default_flow(), indent=2, ensure_ascii=False)
            )
            # 2. Configurar horários de funcionamento padrão
            horario_inicio_config = Configuracao(prefeitura_id=nova_pref.id, chave='HORARIO_INICIO', valor='08:00')
            horario_fim_config = Configuracao(prefeitura_id=nova_pref.id, chave='HORARIO_FIM', valor='18:00')
            dias_funcionamento_config = Configuracao(prefeitura_id=nova_pref.id, chave='DIAS_FUNCIONAMENTO', valor='Segunda,Terca,Quarta,Quinta,Sexta')

            db.session.add_all([
                chatbot_flow_config,
                horario_inicio_config,
                horario_fim_config,
                dias_funcionamento_config
            ])
            db.session.commit()
            # --- FIM DA IMPLEMENTAÇÃO ---

            flash('Nova prefeitura criada e configurada com sucesso!', 'success')
            return redirect(url_for('super_admin.dashboard'))

    return render_template('super_admin/form_prefeitura.html', titulo="Nova Prefeitura")

@bp.route('/prefeituras/<int:id>/editar', methods=['GET', 'POST'])
@super_admin_required
def editar_prefeitura(id):
    prefeitura = Prefeitura.query.get_or_404(id)
    if request.method == 'POST':
        prefeitura.nome_cidade = request.form.get('nome_cidade')
        prefeitura.subdominio = request.form.get('subdominio')
        prefeitura.status_assinatura = request.form.get('status_assinatura')
        # Outros campos
        db.session.commit()
        flash('Prefeitura atualizada com sucesso!', 'success')
        return redirect(url_for('super_admin.dashboard'))
    
    return render_template('super_admin/form_prefeitura.html', titulo="Editar Prefeitura", prefeitura=prefeitura)


@bp.route('/prefeituras/<int:id>/criar-gestor', methods=['GET', 'POST'])
@super_admin_required
def criar_primeiro_gestor(id):
    prefeitura = Prefeitura.query.get_or_404(id)
    if request.method == 'POST':
        nome = request.form.get('nome_completo')
        email = request.form.get('email')
        password = request.form.get('password')

        novo_gestor = Usuario(
            prefeitura_id=id,
            nome_completo=nome,
            email=email,
            role='GESTOR',
            is_active=True
        )
        novo_gestor.set_password(password)
        db.session.add(novo_gestor)

        # --- IMPLEMENTAÇÃO DO TRATAMENTO DE ERROS ---
        try:
            db.session.commit()
            flash(f'Primeiro gestor para {prefeitura.nome_cidade} criado com sucesso!', 'success')
            return redirect(url_for('super_admin.dashboard'))
        except IntegrityError:
            db.session.rollback()
            flash('Erro: Este e-mail já está em uso nesta prefeitura.', 'danger')
            return redirect(url_for('super_admin.criar_primeiro_gestor', id=id))
        # --- FIM DA IMPLEMENTAÇÃO ---
    
    return render_template('super_admin/form_primeiro_gestor.html', prefeitura=prefeitura)