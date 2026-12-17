from flask import Blueprint
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

admin_bp = Blueprint("admin", __name__)
db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "admin.login"
login_manager.login_message = "Войдите в систему для продолжения работы."
login_manager.login_message_category = "info"
csrf = CSRFProtect()

from . import routes  # noqa: E402,F401
