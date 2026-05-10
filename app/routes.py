import os
from flask import Blueprint, render_template, request, redirect, url_for, session, send_from_directory
from datetime import datetime
from .models import db, User, Product, Cart, Order, OrderItem

auth_bp = Blueprint('auth_bp', __name__)

@auth_bp.route('/')
def index():
    return render_template('index.html', username=session.get('username'))

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and user.password == password:
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role
            return redirect('/')
        else:
            return "账号或密码错误"
    return render_template('login.html')

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role')

        exist = User.query.filter_by(username=username).first()
        if exist:
            return "用户名已存在"

        user = User(
            username=username,
            password=password,
            role=role
        )
        db.session.add(user)
        db.session.commit()
        return "注册成功！<a href='/login'>去登录</a>"
    return render_template('register.html')

@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

@auth_bp.route('/category')
def category():
    return render_template('category.html', username=session.get('username'))

@auth_bp.route('/cart')
def cart():
    if 'user_id' not in session:
        return redirect('/login')
    user_id = session['user_id']
    cart_items = Cart.query.filter_by(user_id=user_id).all()
    return render_template('cart.html', cart_items=cart_items, username=session.get('username'))

@auth_bp.route('/add-to-cart', methods=['POST'])
def add_to_cart():
    if 'user_id' not in session:
        return "",403
    data = request.get_json()
    user_id = session['user_id']
    name = data['name']
    desc = data['desc']
    price = float(data['price'])
    img = data.get('img', '')  # 👈 加这一行

    exist = Cart.query.filter_by(user_id=user_id, name=name).first()
    if exist:
        exist.quantity +=1
    else:
        item = Cart(
            user_id=user_id,
            name=name,
            desc=desc,
            price=price,
            img=img  # 👈 加这一行
        )
        db.session.add(item)
    db.session.commit()
    return {"status":"ok"}

@auth_bp.route('/cart/update', methods=['POST'])
def cart_update():
    data = request.get_json()
    idx = int(data['index'])
    user_id = session['user_id']
    items = Cart.query.filter_by(user_id=user_id).all()
    if 0<=idx<len(items):
        items[idx].quantity += int(data.get('change',1))
        if items[idx].quantity <1:
            items[idx].quantity=1
        db.session.commit()
    return "ok"

@auth_bp.route('/cart/delete')
def cart_delete():
    idx = int(request.args.get('index'))
    user_id = session['user_id']
    items = Cart.query.filter_by(user_id=user_id).all()
    if 0<=idx<len(items):
        db.session.delete(items[idx])
        db.session.commit()
    return redirect('/cart')

@auth_bp.route('/create-order', methods=['POST'])
def create_order():
    if 'user_id' not in session:
        return "请先登录"

    user_id = session.get('user_id')
    data = request.get_json()
    selected_indexes = data.get('selected_indexes', [])

    if not selected_indexes:
        return "请选择要结算的商品"

    all_cart_items = Cart.query.filter_by(user_id=user_id).all()
    selected_items = []
    for idx in selected_indexes:
        idx = int(idx)
        if 0 <= idx < len(all_cart_items):
            selected_items.append(all_cart_items[idx])

    if not selected_items:
        return "无有效商品"

    # ✅ 最强安全转换：不管是什么类型，都强转数字
    total = 0.0
    for item in selected_items:
        try:
            price = float(str(item.price).strip())
        except:
            price = 0.0

        try:
            qty = int(str(item.quantity).strip())
        except:
            qty = 1

        total += price * qty

    # 创建订单
    order = Order(
        user_id=user_id,
        order_price=round(total, 2),
        create_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        status="已完成"
    )
    db.session.add(order)
    db.session.flush()

    for item in selected_items:
        oi = OrderItem(
            order_id=order.id,
            user_id=user_id,
            name=item.name,
            price=float(str(item.price)),
            quantity=int(str(item.quantity)),
            img=item.img if hasattr(item, 'img') else ''
        )
        db.session.add(oi)
        db.session.delete(item)

    db.session.commit()
    return "下单成功"

@auth_bp.route('/order')
def order():
    if 'user_id' not in session:
        return redirect('/login')
    orders = Order.query.filter_by(user_id=session['user_id']).all()
    return render_template('order.html', orders=orders, username=session.get('username'))

@auth_bp.route('/seller')
def seller():
    if session.get('role')!='seller':
        return redirect('/')
    products = Product.query.all()
    return render_template('seller.html', products=products)

@auth_bp.route('/seller/add')
def seller_add():
    if session.get('role')!='seller':
        return redirect('/')
    return render_template('seller_add.html')

@auth_bp.route('/seller/do_add', methods=['POST'])
def seller_do_add():
    if session.get('role')!='seller':
        return redirect('/')
    name = request.form['name']
    intro = request.form['intro']
    price = request.form['price']
    img = request.files['img']
    os.makedirs('static/uploads',exist_ok=True)
    img.save(f'static/uploads/{img.filename}')
    p = Product(name=name,intro=intro,price=price,img=img.filename)
    db.session.add(p)
    db.session.commit()
    return "上传成功 <a href='/seller'>返回</a>"

@auth_bp.route('/static/uploads/<filename>')
def show_upload(filename):
    return send_from_directory('../static/uploads',filename)