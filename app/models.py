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


class Conversation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    shop_id = db.Column(db.Integer, db.ForeignKey('shop.id'), nullable=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=True)
    last_message = db.Column(db.Text, default='')
    last_message_time = db.Column(db.String(50), default='')
    last_sender_id = db.Column(db.Integer, default=0)
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    is_active = db.Column(db.Boolean, default=True)
    customer = db.relationship('User', foreign_keys=[user_id], backref='customer_conversations')
    seller = db.relationship('User', foreign_keys=[seller_id], backref='seller_conversations')
    shop = db.relationship('Shop', backref='conversations')
    product = db.relationship('Product', backref='conversations')
    __table_args__ = (db.UniqueConstraint('user_id', 'seller_id', name='uq_user_seller'),)


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey('conversation.id'), nullable=False, index=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    msg_type = db.Column(db.String(20), default='text')
    content = db.Column(db.Text, default='')
    extra_data = db.Column(db.Text, default='{}')
    sequence_id = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='sent')
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.String(50), default='')
    client_msg_id = db.Column(db.String(64), default='')
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    conversation = db.relationship('Conversation', backref='messages')
    sender = db.relationship('User', backref='messages')


class QuickReply(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    category = db.Column(db.String(50), default='通用')
    content = db.Column(db.Text, nullable=False)
    msg_type = db.Column(db.String(20), default='text')
    extra_data = db.Column(db.Text, default='{}')
    variables = db.Column(db.Text, default='[]')
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


class CustomerTag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    tag = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    __table_args__ = (db.UniqueConstraint('seller_id', 'customer_id', 'tag', name='uq_customer_tag'),)


class UserNotificationSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    sound_enabled = db.Column(db.Boolean, default=True)
    sound_type = db.Column(db.String(20), default='default')
    custom_sound = db.Column(db.String(255), default='')
    desktop_notify = db.Column(db.Boolean, default=True)
    muted_conversations = db.Column(db.Text, default='[]')
    theme = db.Column(db.String(10), default='light')


class ChatStatistics(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    date = db.Column(db.String(10), nullable=False)
    inquiry_count = db.Column(db.Integer, default=0)
    response_count = db.Column(db.Integer, default=0)
    converted_count = db.Column(db.Integer, default=0)
    avg_first_response_seconds = db.Column(db.Integer, default=0)
    __table_args__ = (db.UniqueConstraint('seller_id', 'date', name='uq_chat_stats'),)


class AgentStatus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False, index=True)
    status = db.Column(db.String(20), default='offline')
    active_sessions = db.Column(db.Integer, default=0)
    max_sessions = db.Column(db.Integer, default=5)
    last_heartbeat = db.Column(db.String(50), default='')
    updated_at = db.Column(db.String(50), default='')


class TransferRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey('conversation.id'), nullable=False, index=True)
    from_agent_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    to_agent_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reason = db.Column(db.Text, default='')
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


class InternalNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey('conversation.id'), nullable=False, index=True)
    from_agent_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    to_agent_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    content = db.Column(db.Text, nullable=False)
    note_type = db.Column(db.String(20), default='note')
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


class ChatOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey('conversation.id'), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    spec = db.Column(db.Text, default='')
    total_price = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='pending')
    main_order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=True)
    payment_method = db.Column(db.String(20), default='mock')
    created_at = db.Column(db.String(50), default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    updated_at = db.Column(db.String(50), default='')
