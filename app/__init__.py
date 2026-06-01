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
    # QuickReply表: msg_type, extra_data, variables列
    qr_cols = [c['name'] for c in inspector.get_columns('quick_reply')] if 'quick_reply' in inspector.get_table_names() else []
    for col_name, col_def in [('msg_type', "VARCHAR(20) DEFAULT 'text'"),
                              ('extra_data', "TEXT DEFAULT '{}'"),
                              ('variables', "TEXT DEFAULT '[]'")]:
        if col_name not in qr_cols:
            db.session.execute(text(f'ALTER TABLE quick_reply ADD COLUMN {col_name} {col_def}'))

    # 新建表（若不存在则创建）
    existing_tables = inspector.get_table_names()
    db.session.commit()
    new_tables = ['review', 'conversation', 'message', 'quick_reply', 'customer_tag',
                  'user_notification_setting', 'chat_statistics',
                  'agent_status', 'transfer_record', 'internal_note', 'chat_order']
    need_create = any(t not in existing_tables for t in new_tables)
    if need_create:
        db.create_all()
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

    from .chat import init_socketio, chat_bp
    app.register_blueprint(chat_bp)
    init_socketio(app)

    return app
