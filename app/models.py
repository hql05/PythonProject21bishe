from datetime import datetime
from . import db

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True)
    password = db.Column(db.String(80))
    role = db.Column(db.String(20), default="user")
    nickname = db.Column(db.String(50), default='')
    avatar = db.Column(db.String(255), default='')
    phone = db.Column(db.String(20), default='')
    address = db.Column(db.String(255), default='')
    gender = db.Column(db.String(10), default='')
    birthdate = db.Column(db.String(20), default='')
    email = db.Column(db.String(100), default='')
    emergency_contact = db.Column(db.String(50), default='')

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True)

class Shop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True)
    avatar = db.Column(db.String(255), default='')
    intro = db.Column(db.String(500), default='')
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    seller = db.relationship('User', backref='shop', uselist=False)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255))
    intro = db.Column(db.Text)
    price = db.Column(db.Float)
    img = db.Column(db.String(255))
    images = db.Column(db.Text, default='[]')
    stock = db.Column(db.Integer, default=0)
    alert_stock = db.Column(db.Integer, default=10)
    status = db.Column(db.String(20), default="上架")
    delist_reason = db.Column(db.String(255), default='')
    edit_history = db.Column(db.Text, default='[]')
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    shop_id = db.Column(db.Integer, db.ForeignKey('shop.id'))
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    seller = db.relationship('User', backref='products')
    shop = db.relationship('Shop', backref='products')
    category = db.relationship('Category', backref='products')

class Cart(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    product_id = db.Column(db.Integer, default=0)
    name = db.Column(db.String(255))
    desc = db.Column(db.Text)
    price = db.Column(db.Float)
    quantity = db.Column(db.Integer, default=1)
    img = db.Column(db.String(255))

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    order_price = db.Column(db.Float)
    create_time = db.Column(db.String(50))
    status = db.Column(db.String(20), default="待确认")
    cancel_reason = db.Column(db.String(255), default='')
    order_items = db.relationship('OrderItem', backref='order', lazy=True)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    user_id = db.Column(db.Integer)
    product_id = db.Column(db.Integer, default=0)
    name = db.Column(db.String(255))
    price = db.Column(db.Float)
    quantity = db.Column(db.Integer)
    img = db.Column(db.String(255))

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'))
    shop_id = db.Column(db.Integer, db.ForeignKey('shop.id'))
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    rating = db.Column(db.Integer)
    content = db.Column(db.Text)
    created_at = db.Column(db.String(50))
    user = db.relationship('User', backref='reviews')
    product = db.relationship('Product', backref='reviews')
    shop = db.relationship('Shop', backref='reviews')

class StockLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'))
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    old_stock = db.Column(db.Integer)
    new_stock = db.Column(db.Integer)
    change_amount = db.Column(db.Integer)
    reason = db.Column(db.String(100))
    created_at = db.Column(db.String(50))
    product = db.relationship('Product', backref='stock_logs')

class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    fav_type = db.Column(db.String(20))
    target_id = db.Column(db.Integer)
    created_at = db.Column(db.String(50))
