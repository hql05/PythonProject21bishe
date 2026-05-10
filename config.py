import os

# 数据库连接配置（已修正格式和数据库名）
SQLALCHEMY_DATABASE_URI = 'mysql+pymysql://root:He0516Ql19hx@localhost:3306/agri_platform?charset=utf8mb4'
SQLALCHEMY_TRACK_MODIFICATIONS = False
SECRET_KEY = os.urandom(16)