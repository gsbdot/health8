# Arquivo: app/__init__.py

from flask import Flask, redirect, url_for, session
from .config import Config
from .extensions import db, migrate, login_manager
from werkzeug.middleware.proxy_fix import ProxyFix
from .models import SuperAdmin, Usuario
import datetime

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    
    app.jinja_env.globals.update(isinstance=isinstance, SuperAdmin=SuperAdmin)

    # --- NOVA LÓGICA DE CACHE BUSTING ---
    @app.context_processor
    def inject_version():
        # Gera uma nova "versão" a cada reinício do servidor, forçando o download de novos ficheiros.
        return dict(version=datetime.datetime.utcnow().timestamp())
    # --- FIM DA NOVA LÓGICA ---

    @login_manager.user_loader
    def load_user(user_id):
        user_type = session.get('_user_type')
        if user_type == 'super_admin':
            return SuperAdmin.query.get(int(user_id))
        elif user_type == 'usuario':
            prefeitura_id = session.get('prefeitura_id')
            if not prefeitura_id: return None
            return Usuario.query.filter_by(id=user_id, prefeitura_id=prefeitura_id).first()
        return None

    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Por favor, faça login para aceder a esta página.'

    from .auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    from .gestor import bp as gestor_bp
    app.register_blueprint(gestor_bp, url_prefix='/gestor')

    from .paciente_portal import bp as paciente_portal_bp
    app.register_blueprint(paciente_portal_bp, url_prefix='/portal')

    from .super_admin import bp as super_admin_bp
    app.register_blueprint(super_admin_bp)

    from .commands import seed_db_command
    app.cli.add_command(seed_db_command)

    @app.route('/')
    def index():
        from flask_login import current_user
        if current_user.is_authenticated:
            if isinstance(current_user, SuperAdmin):
                return redirect(url_for('super_admin.dashboard'))
            else:
                return redirect(url_for('gestor.dashboard'))
        return redirect(url_for('auth.login'))

    return app