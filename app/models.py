from . import db

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True)
    password = db.Column(db.String(80))
    role = db.Column(db.String(20), default="user")

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255))
    intro = db.Column(db.Text)
    price = db.Column(db.Float)
    img = db.Column(db.String(255))

class Cart(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    name = db.Column(db.String(255))
    desc = db.Column(db.Text)
    price = db.Column(db.Float)
    quantity = db.Column(db.Integer, default=1)
    img = db.Column(db.String(255))  # 👈 加这一行

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    order_price = db.Column(db.Float)
    create_time = db.Column(db.String(50))
    status = db.Column(db.String(20), default="待发货")
    # 关键关联关系，让订单能查到对应的商品
    order_items = db.relationship('OrderItem', backref='order', lazy=True)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    user_id = db.Column(db.Integer)
    name = db.Column(db.String(255))
    price = db.Column(db.Float)
    quantity = db.Column(db.Integer)
    img = db.Column(db.String(255)) # 我帮你加上了img字段，和购物车同步