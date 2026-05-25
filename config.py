import os

# 数据库连接配置
SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(os.path.abspath(os.path.dirname(__file__)), 'data.db')
SQLALCHEMY_TRACK_MODIFICATIONS = False
SECRET_KEY = os.urandom(16)