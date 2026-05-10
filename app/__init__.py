from flask import Flask
from flask_sqlalchemy import SQLAlchemy

# 初始化数据库
db = SQLAlchemy()

def create_app():
    app = Flask(__name__)

    # 加载配置
    app.config.from_object('config')

    # 绑定数据库
    db.init_app(app)

    # 注册蓝图（关键！）
    from .routes import auth_bp
    app.register_blueprint(auth_bp)

    return app
