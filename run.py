from app import create_app, db

app = create_app()

# 必须在上下文里执行数据库操作
with app.app_context():
    # 创建表（如果不存在）
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)