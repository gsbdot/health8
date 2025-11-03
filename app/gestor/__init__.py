# app/gestor/__init__.py
from flask import Blueprint

bp = Blueprint('gestor', __name__, template_folder='templates')

# Importa as rotas no final para evitar importações circulares
from . import routes