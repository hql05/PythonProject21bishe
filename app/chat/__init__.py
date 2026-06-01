from flask_socketio import SocketIO
from flask import Blueprint

socketio = SocketIO()
chat_bp = Blueprint('chat_bp', __name__, url_prefix='/chat')


def init_socketio(app):
    socketio.init_app(app, async_mode='threading', cors_allowed_origins="*", manage_session=False)
    from . import events  # noqa: F401
    return socketio


# 确保 routes 中的路由被注册到 chat_bp
from . import routes  # noqa: F401, E402
