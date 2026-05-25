import json
import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def _migrate_database():
    """为已有SQLite数据库添加新列和新表（若不存在）"""
    from sqlalchemy import inspect, text
    inspector = inspect(db.engine)
    # Cart表: product_id列
    cart_cols = [c['name'] for c in inspector.get_columns('cart')]
    if 'product_id' not in cart_cols:
        db.session.execute(text('ALTER TABLE cart ADD COLUMN product_id INTEGER DEFAULT 0'))
    # User表: 个人资料列
    user_cols = [c['name'] for c in inspector.get_columns('user')]
    for col_name in ['nickname', 'avatar', 'phone', 'address', 'gender', 'birthdate', 'email', 'emergency_contact']:
        if col_name not in user_cols:
            db.session.execute(text(f'ALTER TABLE "user" ADD COLUMN {col_name} VARCHAR(255) DEFAULT \'\''))
    # 新建表（若不存在则创建）
    existing_tables = inspector.get_table_names()
    db.session.commit()
    if 'review' not in existing_tables:
        db.create_all()
        # create_all 只创建不存在的表，不影响已有表
    db.session.commit()


def create_app():
    app = Flask(__name__)

    app.config.from_object('config')
    app.config['UPLOAD_FOLDER'] = os.path.join(app.root_path, 'static', 'uploads')
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

    # 自定义Jinja2过滤器
    app.jinja_env.filters['fromjson'] = lambda x: json.loads(x) if x else []

    db.init_app(app)

    with app.app_context():
        _migrate_database()

    from .routes import auth_bp
    app.register_blueprint(auth_bp)

    return app
