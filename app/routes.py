import os
import json
import uuid
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, session, current_app, jsonify
from .models import db, User, Product, Cart, Order, OrderItem, Category, Shop, Review, StockLog, Favorite

auth_bp = Blueprint('auth_bp', __name__)

ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png'}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload_file(file):
    """保存上传文件，返回(成功, 文件名或错误消息)"""
    if not file or not file.filename:
        return True, None
    if not allowed_file(file.filename):
        return False, '仅支持JPG/PNG格式图片'
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size > MAX_FILE_SIZE:
        return False, '单张图片大小不能超过5MB'
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"
    upload_dir = os.path.join(current_app.root_path, 'static', 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    file.save(os.path.join(upload_dir, filename))
    return True, filename


def init_categories():
    """初始化默认商品分类"""
    defaults = ['茶叶', '水果', '粮米', '禽畜水产']
    for name in defaults:
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name))
    db.session.commit()


# ==================== 公开路由 ====================

@auth_bp.route('/')
def index():
    products = Product.query.filter_by(status='上架').order_by(Product.id.desc()).limit(8).all()
    return render_template('index.html', username=session.get('username'), products=products)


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

        user = User(username=username, password=password, role=role)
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
    cat_id = request.args.get('cat_id', '')
    categories = Category.query.all()
    if cat_id:
        products = Product.query.filter_by(status='上架', category_id=int(cat_id)).order_by(Product.id.desc()).all()
    else:
        products = Product.query.filter_by(status='上架').order_by(Product.id.desc()).all()
    return render_template('category.html', username=session.get('username'),
                           categories=categories, products=products, current_cat=cat_id)


@auth_bp.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    extra_images = json.loads(product.images) if product.images else []
    return render_template('product_detail.html', product=product, extra_images=extra_images,
                           username=session.get('username'))


@auth_bp.route('/shop/<int:shop_id>')
def shop_page(shop_id):
    shop = Shop.query.get_or_404(shop_id)
    products = Product.query.filter_by(shop_id=shop.id, status='上架').order_by(Product.id.desc()).all()
    return render_template('shop.html', shop=shop, products=products, username=session.get('username'))


# ==================== 购物车路由 ====================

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
        return "", 403
    data = request.get_json()
    user_id = session['user_id']
    product_id = int(data.get('product_id', 0))
    name = data['name']
    desc = data['desc']
    price = float(data['price'])
    img = data.get('img', '')

    exist = Cart.query.filter_by(user_id=user_id, name=name).first()
    if exist:
        exist.quantity += 1
    else:
        item = Cart(user_id=user_id, product_id=product_id, name=name, desc=desc, price=price, img=img)
        db.session.add(item)
    db.session.commit()
    return {"status": "ok"}


@auth_bp.route('/cart/update', methods=['POST'])
def cart_update():
    data = request.get_json()
    idx = int(data['index'])
    user_id = session['user_id']
    items = Cart.query.filter_by(user_id=user_id).all()
    if 0 <= idx < len(items):
        items[idx].quantity += int(data.get('change', 1))
        if items[idx].quantity < 1:
            items[idx].quantity = 1
        db.session.commit()
    return "ok"


@auth_bp.route('/cart/delete')
def cart_delete():
    idx = int(request.args.get('index'))
    user_id = session['user_id']
    items = Cart.query.filter_by(user_id=user_id).all()
    if 0 <= idx < len(items):
        db.session.delete(items[idx])
        db.session.commit()
    return redirect('/cart')


# ==================== 订单路由 ====================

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

    total = 0.0
    for item in selected_items:
        try:
            price = float(str(item.price).strip())
        except Exception:
            price = 0.0
        try:
            qty = int(str(item.quantity).strip())
        except Exception:
            qty = 1
        total += price * qty

    order = Order(
        user_id=user_id,
        order_price=round(total, 2),
        create_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        status="待确认"
    )
    db.session.add(order)
    db.session.flush()

    for item in selected_items:
        # 解析 product_id：优先取 Cart 中的值，否则按商品名称反查
        pid = 0
        if hasattr(item, 'product_id') and item.product_id and item.product_id > 0:
            pid = item.product_id
        else:
            found = Product.query.filter_by(name=item.name).first()
            if found:
                pid = found.id
        oi = OrderItem(
            order_id=order.id,
            user_id=user_id,
            product_id=pid,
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
    user_id = session['user_id']
    orders = Order.query.filter_by(user_id=user_id).order_by(Order.create_time.desc()).all()

    # 支持JSON格式返回（供评价系统使用）
    if request.args.get('json') == '1' or request.headers.get('Accept') == 'application/json':
        return jsonify([{
            "id": o.id,
            "order_price": o.order_price,
            "create_time": o.create_time,
            "status": o.status,
            "cancel_reason": o.cancel_reason,
            "items": [{"product_id": oi.product_id, "name": oi.name, "quantity": oi.quantity} for oi in o.order_items]
        } for o in orders])

    return render_template('order.html', orders=orders, username=session.get('username'))


# ==================== 个人中心 ====================

@auth_bp.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect('/login')
    user = User.query.get(session['user_id'])
    if request.method == 'POST':
        user.nickname = request.form.get('nickname', '').strip()
        user.phone = request.form.get('phone', '').strip()
        user.address = request.form.get('address', '').strip()
        user.gender = request.form.get('gender', '')
        user.birthdate = request.form.get('birthdate', '')
        user.email = request.form.get('email', '').strip()
        user.emergency_contact = request.form.get('emergency_contact', '').strip()
        if 'avatar' in request.files and request.files['avatar'].filename:
            ok, result = save_upload_file(request.files['avatar'])
            if ok and result:
                user.avatar = result
        db.session.commit()
        return redirect('/profile')
    return render_template('profile.html', user=user, username=session.get('username'))


# ==================== 商家端 - 店铺管理 ====================

@auth_bp.route('/seller/shop', methods=['GET', 'POST'])
def seller_shop():
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    shop = Shop.query.filter_by(seller_id=seller_id).first()

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        intro = request.form.get('intro', '').strip()

        if not name:
            return "店铺名称不能为空"
        if not intro:
            return "店铺简介不能为空"
        if len(intro) > 500:
            return "店铺简介不能超过500字"

        # 检查名称唯一性
        exist = Shop.query.filter_by(name=name).first()
        if exist and (not shop or exist.id != shop.id):
            return "店铺名称已被使用，请更换"

        avatar_filename = ''
        if 'avatar' in request.files and request.files['avatar'].filename:
            ok, result = save_upload_file(request.files['avatar'])
            if not ok:
                return result
            avatar_filename = result

        if shop:
            shop.name = name
            shop.intro = intro
            if avatar_filename:
                shop.avatar = avatar_filename
        else:
            if not avatar_filename:
                return "请上传店铺头像"
            shop = Shop(name=name, avatar=avatar_filename, intro=intro, seller_id=seller_id)
            db.session.add(shop)

        db.session.commit()
        return redirect('/seller')

    return render_template('seller_shop.html', shop=shop)


# ==================== 商家端 - 商品管理中心 ====================

@auth_bp.route('/seller')
def seller():
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    shop = Shop.query.filter_by(seller_id=seller_id).first()
    categories = Category.query.all()
    products = Product.query.filter_by(seller_id=seller_id).order_by(Product.id.desc()).all()
    return render_template('seller.html', products=products, username=session.get('username'),
                           shop=shop, categories=categories)


@auth_bp.route('/seller/add')
def seller_add():
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    shop = Shop.query.filter_by(seller_id=seller_id).first()
    if not shop:
        return redirect('/seller/shop')
    categories = Category.query.all()
    return render_template('seller_add.html', categories=categories, shop=shop)


@auth_bp.route('/seller/do_add', methods=['POST'])
def seller_do_add():
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    shop = Shop.query.filter_by(seller_id=seller_id).first()
    if not shop:
        return "请先创建店铺"

    name = request.form.get('name', '').strip()
    intro = request.form.get('intro', '')
    price = request.form.get('price', '0')
    stock = request.form.get('stock', '0')
    alert_stock = request.form.get('alert_stock', '10')
    category_id = request.form.get('category_id', '')

    if not name:
        return "商品名称不能为空"
    if not category_id:
        return "请选择商品分类"

    # 处理主图
    img_filename = ''
    if 'img' in request.files and request.files['img'].filename:
        ok, result = save_upload_file(request.files['img'])
        if not ok:
            return result
        img_filename = result

    # 处理多图
    extra_images = []
    if 'extra_images' in request.files:
        for f in request.files.getlist('extra_images'):
            if f.filename:
                ok, result = save_upload_file(f)
                if ok and result:
                    extra_images.append(result)

    # 如果没有上传主图但有多图，取第一张多图作主图
    if not img_filename and extra_images:
        img_filename = extra_images.pop(0)

    try:
        price_val = round(float(price), 2)
        stock_val = int(stock)
        alert_val = int(alert_stock)
        cat_id_val = int(category_id)
    except (ValueError, TypeError):
        return "价格或库存格式不正确"

    p = Product(
        name=name,
        intro=intro,
        price=price_val,
        img=img_filename,
        images=json.dumps(extra_images, ensure_ascii=False),
        stock=stock_val,
        alert_stock=alert_val,
        status='上架',
        seller_id=seller_id,
        shop_id=shop.id,
        category_id=cat_id_val
    )
    db.session.add(p)
    db.session.commit()
    return redirect('/seller')


@auth_bp.route('/seller/edit/<int:product_id>')
def seller_edit(product_id):
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    product = Product.query.get_or_404(product_id)
    if product.seller_id != seller_id:
        return redirect('/seller')
    categories = Category.query.all()
    return render_template('seller_edit.html', product=product, categories=categories)


@auth_bp.route('/seller/do_edit/<int:product_id>', methods=['POST'])
def seller_do_edit(product_id):
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    product = Product.query.get_or_404(product_id)
    if product.seller_id != seller_id:
        return redirect('/seller')

    changes = []
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    new_name = request.form.get('name', '').strip()
    if new_name and new_name != product.name:
        changes.append({"time": now_str, "field": "商品名称", "old": product.name, "new": new_name})
        product.name = new_name

    new_intro = request.form.get('intro', '')
    if new_intro != product.intro:
        changes.append({"time": now_str, "field": "商品说明", "old": product.intro[:50] + "..." if len(product.intro) > 50 else product.intro, "new": new_intro[:50] + "..." if len(new_intro) > 50 else new_intro})
        product.intro = new_intro

    new_price = request.form.get('price', '')
    if new_price:
        try:
            new_price_val = round(float(new_price), 2)
            if new_price_val != product.price:
                changes.append({"time": now_str, "field": "价格", "old": str(product.price), "new": str(new_price_val)})
                product.price = new_price_val
        except (ValueError, TypeError):
            pass

    new_stock = request.form.get('stock', '')
    if new_stock:
        try:
            new_stock_val = int(new_stock)
            if new_stock_val != product.stock:
                changes.append({"time": now_str, "field": "库存", "old": str(product.stock), "new": str(new_stock_val)})
                product.stock = new_stock_val
        except (ValueError, TypeError):
            pass

    new_alert = request.form.get('alert_stock', '')
    if new_alert:
        try:
            new_alert_val = int(new_alert)
            if new_alert_val != product.alert_stock:
                changes.append({"time": now_str, "field": "库存预警", "old": str(product.alert_stock), "new": str(new_alert_val)})
                product.alert_stock = new_alert_val
        except (ValueError, TypeError):
            pass

    new_category = request.form.get('category_id', '')
    if new_category:
        try:
            new_cat_val = int(new_category)
            if new_cat_val != product.category_id:
                old_cat = Category.query.get(product.category_id)
                new_cat = Category.query.get(new_cat_val)
                changes.append({"time": now_str, "field": "商品分类", "old": old_cat.name if old_cat else "无", "new": new_cat.name if new_cat else "无"})
                product.category_id = new_cat_val
        except (ValueError, TypeError):
            pass

    # 处理主图更新
    if 'img' in request.files and request.files['img'].filename:
        ok, result = save_upload_file(request.files['img'])
        if ok and result:
            changes.append({"time": now_str, "field": "商品主图", "old": product.img or "无", "new": result})
            product.img = result

    # 处理额外图片追加
    if 'extra_images' in request.files:
        current_extra = json.loads(product.images) if product.images else []
        for f in request.files.getlist('extra_images'):
            if f.filename:
                ok, result = save_upload_file(f)
                if ok and result:
                    current_extra.append(result)
        if len(current_extra) != len(json.loads(product.images or '[]')):
            changes.append({"time": now_str, "field": "附加图片", "old": f"{len(json.loads(product.images or '[]'))}张", "new": f"{len(current_extra)}张"})
        product.images = json.dumps(current_extra, ensure_ascii=False)

    # 清除指定附加图片
    remove_images = request.form.get('remove_images', '')
    if remove_images:
        current_extra = json.loads(product.images) if product.images else []
        remove_list = remove_images.split(',')
        new_extra = [img for img in current_extra if img not in remove_list]
        if len(new_extra) != len(current_extra):
            changes.append({"time": now_str, "field": "附加图片", "old": f"{len(current_extra)}张", "new": f"{len(new_extra)}张"})
        product.images = json.dumps(new_extra, ensure_ascii=False)

    # 记录编辑历史
    if changes:
        history = json.loads(product.edit_history) if product.edit_history else []
        history.extend(changes)
        product.edit_history = json.dumps(history, ensure_ascii=False)
        db.session.commit()

    return redirect('/seller')


@auth_bp.route('/seller/delist/<int:product_id>', methods=['POST'])
def seller_delist(product_id):
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    product = Product.query.get_or_404(product_id)
    if product.seller_id != seller_id:
        return redirect('/seller')
    reason = request.form.get('reason', '')
    product.status = '下架'
    product.delist_reason = reason
    db.session.commit()
    return redirect('/seller')


@auth_bp.route('/seller/batch_delist', methods=['POST'])
def seller_batch_delist():
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    ids_str = request.form.get('ids', '')
    reason = request.form.get('reason', '')
    if ids_str:
        ids = [int(x) for x in ids_str.split(',') if x.strip().isdigit()]
        Product.query.filter(Product.id.in_(ids), Product.seller_id == seller_id).update(
            {"status": "下架", "delist_reason": reason}, synchronize_session=False
        )
        db.session.commit()
    return redirect('/seller')


@auth_bp.route('/seller/relist/<int:product_id>', methods=['POST'])
def seller_relist(product_id):
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    product = Product.query.get_or_404(product_id)
    if product.seller_id != seller_id:
        return redirect('/seller')
    product.status = '上架'
    product.delist_reason = ''
    db.session.commit()
    return redirect('/seller')


# ==================== 商家端 - 订单中心 ====================

@auth_bp.route('/seller/orders')
def seller_orders():
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']

    # 获取该商家的商品ID和名称列表
    seller_products = Product.query.filter_by(seller_id=seller_id).all()
    seller_product_ids = [p.id for p in seller_products]
    seller_product_names = [p.name for p in seller_products]

    query = Order.query

    status_filter = request.args.get('status', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    amount_min = request.args.get('amount_min', '')
    amount_max = request.args.get('amount_max', '')
    keyword = request.args.get('keyword', '')

    if status_filter:
        query = query.filter(Order.status == status_filter)
    if date_from:
        query = query.filter(Order.create_time >= date_from)
    if date_to:
        query = query.filter(Order.create_time <= date_to + " 23:59:59")
    if amount_min:
        try:
            query = query.filter(Order.order_price >= float(amount_min))
        except ValueError:
            pass
    if amount_max:
        try:
            query = query.filter(Order.order_price <= float(amount_max))
        except ValueError:
            pass
    if keyword:
        try:
            query = query.filter(Order.id == int(keyword))
        except ValueError:
            pass

    all_orders = query.order_by(Order.create_time.desc()).all()

    # 只保留包含该商家商品的订单（优先按 product_id 匹配，fallback 按商品名）
    filtered_orders = []
    for order in all_orders:
        for item in order.order_items:
            if item.product_id in seller_product_ids or item.name in seller_product_names:
                filtered_orders.append(order)
                break

    return render_template('seller_orders.html', orders=filtered_orders, username=session.get('username'))


@auth_bp.route('/seller/order/<int:order_id>')
def seller_order_detail(order_id):
    if session.get('role') != 'seller':
        return redirect('/')
    order = Order.query.get_or_404(order_id)
    return render_template('seller_order_detail.html', order=order)


@auth_bp.route('/seller/order/confirm/<int:order_id>', methods=['POST'])
def seller_confirm_order(order_id):
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    order = Order.query.get_or_404(order_id)
    if order.status != '待确认':
        return redirect('/seller/orders')

    # 检查库存是否充足
    insufficient = []
    for item in order.order_items:
        if item.product_id:
            product = Product.query.get(item.product_id)
            if product and product.seller_id == seller_id:
                if product.stock < item.quantity:
                    insufficient.append(f"{product.name}(库存{product.stock},需要{item.quantity})")

    if insufficient:
        return "库存不足：" + "; ".join(insufficient) + "。<a href='/seller/orders'>返回</a>"

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for item in order.order_items:
        if item.product_id:
            product = Product.query.get(item.product_id)
            if product and product.seller_id == seller_id:
                old_stock = product.stock
                product.stock = old_stock - item.quantity
                log = StockLog(product_id=product.id, seller_id=seller_id,
                               old_stock=old_stock, new_stock=product.stock,
                               change_amount=-item.quantity, reason=f"订单#{order_id}确认",
                               created_at=now_str)
                db.session.add(log)

    order.status = '已确认'
    db.session.commit()
    return redirect('/seller/orders')


@auth_bp.route('/seller/order/cancel/<int:order_id>', methods=['POST'])
def seller_cancel_order(order_id):
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    order = Order.query.get_or_404(order_id)
    if order.status != '待确认':
        return redirect('/seller/orders')

    reason = request.form.get('reason', '')
    order.status = '已取消'
    order.cancel_reason = reason

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 仅恢复已确认过的订单的库存——待确认订单取消时本来就没扣库存
    # 但考虑到订单可能经历"待确认→已确认"再被取消的场景（当前系统不支持），这里保持兼容
    for item in order.order_items:
        if item.product_id:
            product = Product.query.get(item.product_id)
            if product and product.seller_id == seller_id:
                old_stock = product.stock
                product.stock += item.quantity
                log = StockLog(product_id=product.id, seller_id=seller_id,
                               old_stock=old_stock, new_stock=product.stock,
                               change_amount=item.quantity, reason=f"订单#{order_id}取消",
                               created_at=now_str)
                db.session.add(log)

    db.session.commit()
    return redirect('/seller/orders')


# ==================== 商品搜索 ====================

@auth_bp.route('/search')
def search():
    q = request.args.get('q', '').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 12

    if not q:
        return render_template('search.html', keyword='', products=[], total=0,
                               page=1, total_pages=0, username=session.get('username'))

    pattern = f"%{q}%"
    base_query = Product.query.filter(
        Product.status == '上架',
        db.or_(Product.name.like(pattern), Product.intro.like(pattern))
    )
    total = base_query.count()
    total_pages = (total + per_page - 1) // per_page
    products = base_query.order_by(Product.id.desc()).offset((page - 1) * per_page).limit(per_page).all()

    return render_template('search.html', keyword=q, products=products, total=total,
                           page=page, total_pages=total_pages, username=session.get('username'))


# ==================== 商品评价 ====================

@auth_bp.route('/review/add', methods=['POST'])
def review_add():
    if 'user_id' not in session:
        return jsonify({"error": "请先登录"}), 403
    user_id = session['user_id']
    data = request.get_json()
    product_id = int(data.get('product_id', 0))
    order_id = int(data.get('order_id', 0))
    rating = int(data.get('rating', 5))
    content = data.get('content', '').strip()

    if not content:
        return jsonify({"error": "评价内容不能为空"}), 400
    if rating < 1 or rating > 5:
        return jsonify({"error": "评分需在1-5之间"}), 400

    order = Order.query.get(order_id)
    if not order or order.user_id != user_id:
        return jsonify({"error": "订单不存在"}), 403
    if order.status != '已确认':
        return jsonify({"error": "订单未确认，无法评价"}), 403

    existing = Review.query.filter_by(user_id=user_id, product_id=product_id, order_id=order_id).first()
    if existing:
        return jsonify({"error": "该订单已评价过此商品"}), 400

    product = Product.query.get(product_id)
    if not product:
        return jsonify({"error": "商品不存在"}), 404

    review = Review(
        user_id=user_id, product_id=product_id, shop_id=product.shop_id,
        order_id=order_id, rating=rating, content=content,
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )
    db.session.add(review)
    db.session.commit()
    return jsonify({"status": "ok", "id": review.id})


@auth_bp.route('/product/<int:product_id>/reviews')
def product_reviews(product_id):
    reviews = Review.query.filter_by(product_id=product_id).order_by(Review.created_at.desc()).all()
    return jsonify([{
        "id": r.id, "rating": r.rating, "content": r.content,
        "username": r.user.username if r.user else "匿名",
        "avatar": r.user.avatar if r.user else "",
        "created_at": r.created_at
    } for r in reviews])


@auth_bp.route('/shop/<int:shop_id>/reviews')
def shop_reviews(shop_id):
    reviews = Review.query.filter_by(shop_id=shop_id).order_by(Review.created_at.desc()).all()
    return jsonify([{
        "id": r.id, "rating": r.rating, "content": r.content,
        "username": r.user.username if r.user else "匿名",
        "product_name": r.product.name if r.product else "",
        "created_at": r.created_at
    } for r in reviews])


# ==================== 商家端 - 批量库存管理 ====================

@auth_bp.route('/seller/batch_stock', methods=['POST'])
def seller_batch_stock():
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    ids_str = request.form.get('ids', '')
    action = request.form.get('action', 'set')
    amount_str = request.form.get('amount', '0')

    if not ids_str:
        return redirect('/seller')

    try:
        amount = int(amount_str)
    except ValueError:
        return "请输入有效数量"

    ids = [int(x) for x in ids_str.split(',') if x.strip().isdigit()]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for pid in ids:
        product = Product.query.get(pid)
        if not product or product.seller_id != seller_id:
            continue
        old_stock = product.stock
        if action == 'set':
            product.stock = max(0, amount)
        elif action == 'add':
            product.stock = max(0, old_stock + amount)
        elif action == 'reduce':
            product.stock = max(0, old_stock - amount)

        if product.stock != old_stock:
            log = StockLog(product_id=product.id, seller_id=seller_id,
                           old_stock=old_stock, new_stock=product.stock,
                           change_amount=product.stock - old_stock,
                           reason=f"批量调整({action})", created_at=now_str)
            db.session.add(log)

    db.session.commit()
    return redirect('/seller')


@auth_bp.route('/seller/stock_log/<int:product_id>')
def seller_stock_log(product_id):
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    product = Product.query.get_or_404(product_id)
    if product.seller_id != seller_id:
        return redirect('/seller')
    logs = StockLog.query.filter_by(product_id=product_id).order_by(StockLog.created_at.desc()).limit(50).all()
    return render_template('seller_stock_log.html', product=product, logs=logs,
                           username=session.get('username'))


# ==================== 用户收藏 ====================

@auth_bp.route('/favorite/toggle', methods=['POST'])
def favorite_toggle():
    if 'user_id' not in session:
        return jsonify({"error": "请先登录"}), 403
    user_id = session['user_id']
    data = request.get_json()
    fav_type = data.get('type', 'product')
    target_id = int(data.get('target_id', 0))

    if fav_type not in ('product', 'shop'):
        return jsonify({"error": "无效的收藏类型"}), 400

    existing = Favorite.query.filter_by(user_id=user_id, fav_type=fav_type, target_id=target_id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return jsonify({"status": "removed"})
    else:
        fav = Favorite(user_id=user_id, fav_type=fav_type, target_id=target_id,
                       created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        db.session.add(fav)
        db.session.commit()
        return jsonify({"status": "added", "id": fav.id})


@auth_bp.route('/favorite/status')
def favorite_status():
    if 'user_id' not in session:
        return jsonify({}), 403
    user_id = session['user_id']
    favs = Favorite.query.filter_by(user_id=user_id).all()
    result = {}
    for f in favs:
        key = f"{f.fav_type}_{f.target_id}"
        result[key] = True
    return jsonify(result)


@auth_bp.route('/favorites')
def favorites():
    if 'user_id' not in session:
        return redirect('/login')
    user_id = session['user_id']
    fav_type = request.args.get('type', 'product')

    favs = Favorite.query.filter_by(user_id=user_id, fav_type=fav_type).order_by(Favorite.created_at.desc()).all()
    items = []
    for f in favs:
        if f.fav_type == 'product':
            obj = Product.query.get(f.target_id)
        else:
            obj = Shop.query.get(f.target_id)
        if obj:
            items.append(obj)

    return render_template('favorites.html', items=items, fav_type=fav_type,
                           username=session.get('username'))


