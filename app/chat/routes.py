import os
import json
import uuid
from datetime import datetime
from flask import render_template, request, redirect, url_for, session, current_app, jsonify
from app.chat import chat_bp
from app.models import db, User, Product, Shop, Conversation, Message, QuickReply, CustomerTag, ChatStatistics
from app.models import AgentStatus, TransferRecord, InternalNote, ChatOrder, Order, OrderItem


ALLOWED_IMG_EXTENSIONS = {'jpg', 'jpeg', 'png', 'gif'}
MAX_IMG_SIZE = 10 * 1024 * 1024  # 10MB


def _allowed_image(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_IMG_EXTENSIONS


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@chat_bp.route('/upload', methods=['POST'])
def chat_upload():
    """上传聊天图片"""
    if 'user_id' not in session:
        return jsonify({'error': '请先登录'}), 403
    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify({'error': '未选择文件'}), 400
    if not _allowed_image(file.filename):
        return jsonify({'error': '仅支持JPG/PNG/GIF格式'}), 400
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size > MAX_IMG_SIZE:
        return jsonify({'error': '图片大小不能超过10MB'}), 400
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"chat_{uuid.uuid4().hex}.{ext}"
    upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'chat')
    os.makedirs(upload_dir, exist_ok=True)
    file.save(os.path.join(upload_dir, filename))
    return jsonify({'status': 'ok', 'filename': filename})


@chat_bp.route('/conversations')
def list_conversations():
    """获取当前用户的会话列表（JSON）"""
    if 'user_id' not in session:
        return jsonify([]), 403
    user_id = session['user_id']
    convs = Conversation.query.filter(
        db.or_(Conversation.user_id == user_id, Conversation.seller_id == user_id),
        Conversation.is_active == True
    ).order_by(Conversation.last_message_time.desc()).all()

    result = []
    for c in convs:
        other_id = c.seller_id if user_id == c.user_id else c.user_id
        other = db.session.get(User, other_id)
        shop = db.session.get(Shop, c.shop_id) if c.shop_id else None
        unread = Message.query.filter_by(
            conversation_id=c.id, is_read=False
        ).filter(Message.sender_id != user_id).count()

        result.append({
            'id': c.id, 'user_id': c.user_id, 'seller_id': c.seller_id,
            'shop_id': c.shop_id, 'product_id': c.product_id,
            'last_message': c.last_message, 'last_message_time': c.last_message_time,
            'last_sender_id': c.last_sender_id,
            'other_name': other.nickname or other.username if other else '',
            'other_avatar': other.avatar if other else '',
            'shop_name': shop.name if shop else '',
            'unread_count': unread
        })
    return jsonify(result)


@chat_bp.route('/unread')
def total_unread():
    """获取未读消息总数"""
    if 'user_id' not in session:
        return jsonify({'total': 0})
    user_id = session['user_id']
    count = 0
    convs = Conversation.query.filter(
        db.or_(Conversation.user_id == user_id, Conversation.seller_id == user_id)
    ).all()
    for c in convs:
        count += Message.query.filter_by(
            conversation_id=c.id, is_read=False
        ).filter(Message.sender_id != user_id).count()
    return jsonify({'total': min(count, 99)})


@chat_bp.route('/start/<int:shop_id>')
def start_chat(shop_id):
    """从商品详情页发起聊天：创建或查找会话，重定向到聊天页面"""
    if 'user_id' not in session:
        return redirect('/login')
    user_id = session['user_id']
    shop = db.session.get(Shop, shop_id)
    if not shop:
        return "店铺不存在", 404
    seller_id = shop.seller_id

    if user_id == seller_id:
        return "不能和自己聊天", 400

    product_id = request.args.get('product_id', type=int)

    conv = Conversation.query.filter_by(
        user_id=user_id, seller_id=seller_id
    ).first()
    if not conv:
        conv = Conversation(
            user_id=user_id, seller_id=seller_id,
            shop_id=shop_id, product_id=product_id
        )
        db.session.add(conv)
        db.session.commit()

    return redirect(f'/chat/window/{conv.id}')


@chat_bp.route('/window/<int:conversation_id>')
def chat_window(conversation_id):
    """聊天窗口页面"""
    if 'user_id' not in session:
        return redirect('/login')
    user_id = session['user_id']
    conv = db.session.get(Conversation, conversation_id)
    if not conv or (conv.user_id != user_id and conv.seller_id != user_id):
        return redirect('/')

    other_id = conv.seller_id if user_id == conv.user_id else conv.user_id
    other = db.session.get(User, other_id)
    shop = db.session.get(Shop, conv.shop_id) if conv.shop_id else None
    product = db.session.get(Product, conv.product_id) if conv.product_id else None

    return render_template('chat/chat_window.html',
                           conversation=conv, other=other, shop=shop,
                           product=product, username=session.get('username'))


# ==================== 商家端快捷回复 ====================

@chat_bp.route('/quick-replies', methods=['GET'])
def list_quick_replies():
    if session.get('role') != 'seller':
        return jsonify([]), 403
    query = QuickReply.query.filter_by(seller_id=session['user_id'])
    search = request.args.get('search', '').strip()
    category = request.args.get('category', '').strip()
    msg_type = request.args.get('type', '').strip()
    if search:
        query = query.filter(QuickReply.content.like(f'%{search}%'))
    if category:
        query = query.filter_by(category=category)
    if msg_type:
        query = query.filter_by(msg_type=msg_type)
    replies = query.order_by(QuickReply.category, QuickReply.sort_order).all()
    return jsonify([{
        'id': r.id, 'category': r.category, 'content': r.content,
        'msg_type': r.msg_type, 'extra_data': r.extra_data,
        'variables': r.variables
    } for r in replies])


@chat_bp.route('/quick-replies', methods=['POST'])
def add_quick_reply():
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    data = request.get_json()
    content = data.get('content', '').strip()
    category = data.get('category', '通用').strip()
    msg_type = data.get('msg_type', 'text').strip()
    extra_data = data.get('extra_data', '{}')
    variables = data.get('variables', '[]')
    if not content:
        return jsonify({'error': '内容不能为空'}), 400
    if msg_type not in ('text', 'image', 'link'):
        return jsonify({'error': '无效的消息类型'}), 400
    r = QuickReply(seller_id=session['user_id'], category=category, content=content,
                   msg_type=msg_type, extra_data=extra_data, variables=variables,
                   sort_order=QuickReply.query.filter_by(seller_id=session['user_id']).count())
    db.session.add(r)
    db.session.commit()
    return jsonify({'status': 'ok', 'id': r.id})


@chat_bp.route('/quick-replies/<int:reply_id>', methods=['PUT'])
def update_quick_reply(reply_id):
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    r = db.session.get(QuickReply, reply_id)
    if not r or r.seller_id != session['user_id']:
        return jsonify({'error': '不存在'}), 404
    data = request.get_json()
    if 'content' in data:
        r.content = data['content'].strip()
    if 'category' in data:
        r.category = data['category'].strip()
    if 'msg_type' in data:
        r.msg_type = data['msg_type'].strip()
    if 'extra_data' in data:
        r.extra_data = data['extra_data']
    if 'variables' in data:
        r.variables = data['variables']
    db.session.commit()
    return jsonify({'status': 'ok'})


@chat_bp.route('/quick-replies/<int:reply_id>', methods=['DELETE'])
def delete_quick_reply(reply_id):
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    r = db.session.get(QuickReply, reply_id)
    if not r or r.seller_id != session['user_id']:
        return jsonify({'error': '不存在'}), 404
    db.session.delete(r)
    db.session.commit()
    return jsonify({'status': 'ok'})


# ==================== 商家端客户标签 ====================

@chat_bp.route('/customer-tags/<int:customer_id>', methods=['GET'])
def list_customer_tags(customer_id):
    if session.get('role') != 'seller':
        return jsonify([]), 403
    tags = CustomerTag.query.filter_by(
        seller_id=session['user_id'], customer_id=customer_id).all()
    return jsonify([{'id': t.id, 'tag': t.tag} for t in tags])


@chat_bp.route('/customer-tags/<int:customer_id>', methods=['POST'])
def add_customer_tag(customer_id):
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    data = request.get_json()
    tag = data.get('tag', '').strip()
    if not tag:
        return jsonify({'error': '标签不能为空'}), 400
    existing = CustomerTag.query.filter_by(
        seller_id=session['user_id'], customer_id=customer_id, tag=tag).first()
    if existing:
        return jsonify({'error': '标签已存在'}), 400
    t = CustomerTag(seller_id=session['user_id'], customer_id=customer_id, tag=tag)
    db.session.add(t)
    db.session.commit()
    return jsonify({'status': 'ok', 'id': t.id})


@chat_bp.route('/customer-tags/<int:customer_id>/<int:tag_id>', methods=['DELETE'])
def remove_customer_tag(customer_id, tag_id):
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    t = db.session.get(CustomerTag, tag_id)
    if not t or t.seller_id != session['user_id']:
        return jsonify({'error': '不存在'}), 404
    db.session.delete(t)
    db.session.commit()
    return jsonify({'status': 'ok'})


# ==================== 商家端通知设置 ====================

@chat_bp.route('/settings', methods=['GET'])
def get_settings():
    if 'user_id' not in session:
        return jsonify({}), 403
    from app.models import UserNotificationSetting
    s = UserNotificationSetting.query.filter_by(user_id=session['user_id']).first()
    if not s:
        return jsonify({
            'sound_enabled': True, 'sound_type': 'default',
            'desktop_notify': True, 'theme': 'light'
        })
    return jsonify({
        'sound_enabled': s.sound_enabled, 'sound_type': s.sound_type,
        'desktop_notify': s.desktop_notify, 'theme': s.theme
    })


@chat_bp.route('/settings', methods=['PUT'])
def update_settings():
    if 'user_id' not in session:
        return jsonify({'error': '请先登录'}), 403
    from app.models import UserNotificationSetting
    s = UserNotificationSetting.query.filter_by(user_id=session['user_id']).first()
    if not s:
        s = UserNotificationSetting(user_id=session['user_id'])
        db.session.add(s)
    data = request.get_json() or {}
    if 'sound_enabled' in data:
        s.sound_enabled = bool(data['sound_enabled'])
    if 'sound_type' in data:
        s.sound_type = data['sound_type']
    if 'desktop_notify' in data:
        s.desktop_notify = bool(data['desktop_notify'])
    if 'theme' in data:
        s.theme = data['theme']
    db.session.commit()
    return jsonify({'status': 'ok'})


# ==================== 模板分类 ====================

@chat_bp.route('/template-categories')
def template_categories():
    if session.get('role') != 'seller':
        return jsonify([]), 403
    rows = db.session.query(QuickReply.category).filter_by(
        seller_id=session['user_id']).distinct().all()
    return jsonify([r[0] for r in rows])


# ==================== 模板变量解析 ====================

@chat_bp.route('/quick-replies/<int:reply_id>/resolve', methods=['POST'])
def resolve_template(reply_id):
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    r = db.session.get(QuickReply, reply_id)
    if not r or r.seller_id != session['user_id']:
        return jsonify({'error': '不存在'}), 404
    data = request.get_json() or {}
    cid = data.get('conversation_id')
    text = r.content
    conv = db.session.get(Conversation, cid) if cid else None
    if conv:
        customer = db.session.get(User, conv.user_id)
        product = db.session.get(Product, conv.product_id) if conv.product_id else None
        shop = db.session.get(Shop, conv.shop_id) if conv.shop_id else None
        if customer:
            text = text.replace('{{customer_name}}', customer.nickname or customer.username or '客户')
        if product:
            text = text.replace('{{product_name}}', product.name)
        if shop:
            text = text.replace('{{shop_name}}', shop.name)
    text = text.replace('{{customer_name}}', '客户')
    text = text.replace('{{product_name}}', '商品')
    text = text.replace('{{shop_name}}', '店铺')
    return jsonify({'resolved': text, 'msg_type': r.msg_type, 'extra_data': json.loads(r.extra_data) if r.extra_data else {}})


# ==================== 订单卡片 ====================

@chat_bp.route('/orders/<int:order_id>/card')
def order_card(order_id):
    if 'user_id' not in session:
        return jsonify({'error': '请先登录'}), 403
    o = db.session.get(Order, order_id)
    if not o:
        return jsonify({'error': '订单不存在'}), 404
    items = []
    for item in o.order_items:
        items.append({
            'id': item.id, 'name': item.name, 'price': item.price,
            'quantity': item.quantity, 'img': item.img
        })
    return jsonify({
        'id': o.id, 'order_price': o.order_price, 'status': o.status,
        'create_time': o.create_time, 'items': items
    })


# ==================== 聊天内下单 ====================

@chat_bp.route('/products/search')
def search_products():
    q = request.args.get('q', '').strip()
    shop_id = request.args.get('shop_id', type=int)
    query = Product.query.filter_by(status='上架')
    if shop_id:
        query = query.filter_by(shop_id=shop_id)
    if q:
        query = query.filter(Product.name.like(f'%{q}%'))
    products = query.limit(20).all()
    return jsonify([{
        'id': p.id, 'name': p.name, 'price': p.price,
        'img': p.img, 'stock': p.stock, 'intro': (p.intro or '')[:80]
    } for p in products])


@chat_bp.route('/orders', methods=['POST'])
def create_chat_order():
    if 'user_id' not in session:
        return jsonify({'error': '请先登录'}), 403
    data = request.get_json() or {}
    product_id = data.get('product_id')
    quantity = data.get('quantity', 1)
    spec = data.get('spec', '')
    conversation_id = data.get('conversation_id')

    product = db.session.get(Product, product_id)
    if not product or product.status != '上架':
        return jsonify({'error': '商品不可购买'}), 400
    if product.stock < quantity:
        return jsonify({'error': '库存不足'}), 400

    user_id = session['user_id']
    total_price = product.price * quantity
    now_str = _now()

    # 创建正式订单
    order = Order(user_id=user_id, order_price=total_price,
                  create_time=now_str, status='待确认')
    db.session.add(order)
    db.session.flush()

    item = OrderItem(order_id=order.id, user_id=user_id, product_id=product.id,
                     name=product.name, price=product.price, quantity=quantity,
                     img=product.img or '')
    db.session.add(item)

    # 创建聊天订单追踪
    conv = db.session.get(Conversation, conversation_id)
    seller_id = conv.seller_id if conv else product.seller_id
    chat_order = ChatOrder(conversation_id=conversation_id or 0,
                           customer_id=user_id, seller_id=seller_id,
                           product_id=product.id, quantity=quantity,
                           spec=json.dumps(spec, ensure_ascii=False) if isinstance(spec, dict) else spec,
                           total_price=total_price, status='pending',
                           main_order_id=order.id)
    db.session.add(chat_order)

    # 扣库存
    product.stock -= quantity

    db.session.commit()

    return jsonify({
        'status': 'ok', 'chat_order_id': chat_order.id,
        'order_id': order.id, 'total_price': total_price
    })


@chat_bp.route('/orders/<int:order_id>')
def get_chat_order(order_id):
    if 'user_id' not in session:
        return jsonify({'error': '请先登录'}), 403
    co = db.session.get(ChatOrder, order_id)
    if not co:
        return jsonify({'error': '不存在'}), 404
    o = db.session.get(Order, co.main_order_id) if co.main_order_id else None
    return jsonify({
        'id': co.id, 'status': co.status, 'total_price': co.total_price,
        'quantity': co.quantity, 'product_id': co.product_id,
        'main_order_id': co.main_order_id,
        'order_status': o.status if o else ''
    })


@chat_bp.route('/orders/<int:order_id>/status', methods=['PUT'])
def update_chat_order_status(order_id):
    if 'user_id' not in session:
        return jsonify({'error': '请先登录'}), 403
    co = db.session.get(ChatOrder, order_id)
    if not co:
        return jsonify({'error': '不存在'}), 404
    data = request.get_json() or {}
    new_status = data.get('status', '').strip()
    valid = ['confirmed', 'paid', 'cancelled']
    if new_status not in valid:
        return jsonify({'error': '无效状态'}), 400
    co.status = new_status
    co.updated_at = _now()
    # 同步更新正式订单
    if co.main_order_id:
        o = db.session.get(Order, co.main_order_id)
        if o:
            if new_status == 'confirmed':
                o.status = '已确认'
            elif new_status == 'cancelled':
                o.status = '已取消'
    db.session.commit()
    return jsonify({'status': 'ok'})


# ==================== 多客服协作 ====================

@chat_bp.route('/agents')
def list_agents():
    if session.get('role') != 'seller':
        return jsonify([]), 403
    sellers = User.query.filter_by(role='seller').all()
    result = []
    for s in sellers:
        agent = AgentStatus.query.filter_by(seller_id=s.id).first()
        result.append({
            'id': s.id, 'name': s.nickname or s.username,
            'avatar': s.avatar,
            'status': agent.status if agent else 'offline',
            'active_sessions': agent.active_sessions if agent else 0
        })
    return jsonify(result)


@chat_bp.route('/agents/status', methods=['PUT'])
def update_agent_status():
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    data = request.get_json() or {}
    new_status = data.get('status', 'online').strip()
    if new_status not in ('online', 'busy', 'offline'):
        return jsonify({'error': '无效状态'}), 400
    agent = AgentStatus.query.filter_by(seller_id=session['user_id']).first()
    if not agent:
        agent = AgentStatus(seller_id=session['user_id'])
        db.session.add(agent)
    agent.status = new_status
    agent.last_heartbeat = _now()
    agent.updated_at = _now()
    db.session.commit()
    return jsonify({'status': 'ok'})


@chat_bp.route('/transfer', methods=['POST'])
def transfer_conversation():
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    data = request.get_json() or {}
    conversation_id = data.get('conversation_id')
    to_agent_id = data.get('to_agent_id')
    reason = data.get('reason', '').strip()
    conv = db.session.get(Conversation, conversation_id)
    if not conv or conv.seller_id != session['user_id']:
        return jsonify({'error': '无权操作此会话'}), 403
    to_user = db.session.get(User, to_agent_id)
    if not to_user or to_user.role != 'seller':
        return jsonify({'error': '目标客服无效'}), 400
    # 记录转接
    tr = TransferRecord(conversation_id=conversation_id,
                        from_agent_id=session['user_id'],
                        to_agent_id=to_agent_id, reason=reason)
    db.session.add(tr)
    # 更新会话卖家
    conv.seller_id = to_agent_id
    db.session.commit()
    return jsonify({'status': 'ok', 'transfer_id': tr.id})


@chat_bp.route('/transfer/<int:conversation_id>/history')
def transfer_history(conversation_id):
    if session.get('role') != 'seller':
        return jsonify([]), 403
    records = TransferRecord.query.filter_by(conversation_id=conversation_id).order_by(
        TransferRecord.created_at.desc()).all()
    result = []
    for r in records:
        fa = db.session.get(User, r.from_agent_id)
        ta = db.session.get(User, r.to_agent_id)
        result.append({
            'id': r.id,
            'from_name': fa.nickname or fa.username if fa else '',
            'to_name': ta.nickname or ta.username if ta else '',
            'reason': r.reason, 'created_at': r.created_at
        })
    return jsonify(result)


@chat_bp.route('/notes/<int:conversation_id>')
def list_notes(conversation_id):
    if session.get('role') != 'seller':
        return jsonify([]), 403
    notes = InternalNote.query.filter_by(conversation_id=conversation_id).order_by(
        InternalNote.created_at.asc()).all()
    result = []
    for n in notes:
        fa = db.session.get(User, n.from_agent_id)
        result.append({
            'id': n.id,
            'from_name': fa.nickname or fa.username if fa else '',
            'content': n.content, 'note_type': n.note_type,
            'created_at': n.created_at
        })
    return jsonify(result)


@chat_bp.route('/notes', methods=['POST'])
def add_note():
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    data = request.get_json() or {}
    conversation_id = data.get('conversation_id')
    content = data.get('content', '').strip()
    to_agent_id = data.get('to_agent_id')
    note_type = data.get('note_type', 'note').strip()
    if not content or not conversation_id:
        return jsonify({'error': '参数不完整'}), 400
    n = InternalNote(conversation_id=conversation_id,
                     from_agent_id=session['user_id'],
                     to_agent_id=to_agent_id if to_agent_id else None,
                     content=content, note_type=note_type)
    db.session.add(n)
    db.session.commit()
    return jsonify({'status': 'ok', 'id': n.id})


# ==================== 商家端消息中心页面 ====================

@chat_bp.route('/seller/statistics')
def seller_statistics():
    """获取商家聊天统计数据"""
    if session.get('role') != 'seller':
        return jsonify({'error': '无权限'}), 403
    seller_id = session['user_id']
    from datetime import datetime, timedelta
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    result = {}
    stats_all = ChatStatistics.query.filter_by(seller_id=seller_id).filter(
        ChatStatistics.date >= week_ago
    ).all()

    today_data = {'inquiry': 0, 'response': 0, 'converted': 0, 'avg_response': 0}
    yesterday_data = {'inquiry': 0, 'response': 0, 'converted': 0, 'avg_response': 0}
    week_total = {'inquiry': 0, 'response': 0, 'converted': 0}

    for s in stats_all:
        if s.date == today:
            today_data = {'inquiry': s.inquiry_count, 'response': s.response_count,
                          'converted': s.converted_count, 'avg_response': s.avg_first_response_seconds}
        if s.date == yesterday:
            yesterday_data = {'inquiry': s.inquiry_count, 'response': s.response_count,
                              'converted': s.converted_count, 'avg_response': s.avg_first_response_seconds}
        week_total['inquiry'] += s.inquiry_count
        week_total['response'] += s.response_count
        week_total['converted'] += s.converted_count

    # 响应率
    if week_total['inquiry'] > 0:
        week_total['response_rate'] = round(week_total['response'] / week_total['inquiry'] * 100, 1)
    else:
        week_total['response_rate'] = 0

    if today_data['inquiry'] > 0:
        today_data['response_rate'] = round(today_data['response'] / today_data['inquiry'] * 100, 1)
    else:
        today_data['response_rate'] = 0

    if yesterday_data['inquiry'] > 0:
        yesterday_data['response_rate'] = round(yesterday_data['response'] / yesterday_data['inquiry'] * 100, 1)
    else:
        yesterday_data['response_rate'] = 0

    return jsonify({
        'today': today_data,
        'yesterday': yesterday_data,
        'week': week_total
    })


@chat_bp.route('/seller/messages')
def seller_messages_page():
    """商家端消息中心完整页面"""
    if session.get('role') != 'seller':
        return redirect('/')
    seller_id = session['user_id']
    shop = Shop.query.filter_by(seller_id=seller_id).first()
    return render_template('chat/seller_messages.html',
                           username=session.get('username'), shop=shop)
