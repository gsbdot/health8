# app/super_admin/__init__.py
from flask import Blueprint

bp = Blueprint('super_admin', __name__, template_folder='templates', url_prefix='/super-admin')

from . import routes