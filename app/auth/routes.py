# Arquivo: app/auth/routes.py

from . import bp
from flask import render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, current_user
from app.models import Usuario, Prefeitura, SuperAdmin
from app.extensions import db

@bp.route('/login', methods=['GET', 'POST'])
def login():
    # --- LÓGICA DE REDIRECIONAMENTO CORRIGIDA ---
    if current_user.is_authenticated:
        if isinstance(current_user, SuperAdmin):
            return redirect(url_for('super_admin.dashboard'))
        return redirect(url_for('gestor.dashboard'))
    
    if request.method == 'POST':
        subdominio = request.form.get('subdominio')
        email = request.form.get('email')
        password = request.form.get('password')

        prefeitura = Prefeitura.query.filter_by(subdominio=subdominio).first()

        if not prefeitura:
            flash('Identificador da prefeitura inválido ou não encontrado.', 'danger')
            return redirect(url_for('auth.login'))

        user = Usuario.query.filter_by(email=email, prefeitura_id=prefeitura.id).first()

        if user is None or not user.check_password(password) or not user.is_active:
            flash('Email ou senha inválidos para esta prefeitura.', 'danger')
            return redirect(url_for('auth.login'))
        
        # Define o tipo de utilizador na sessão para o user_loader
        session['_user_type'] = 'usuario'
        session['prefeitura_id'] = prefeitura.id
        
        login_user(user, remember=True)
        flash('Login realizado com sucesso!', 'success')
        return redirect(url_for('gestor.dashboard'))

    return render_template('auth/login.html')

@bp.route('/logout')
def logout():
    logout_user()
    session.clear() # Limpa toda a sessão para garantir
    flash('Você foi desconectado.', 'info')
    return redirect(url_for('auth.login'))