import json
import uuid
from datetime import datetime
from flask import session, request
from flask_socketio import emit, join_room, leave_room, disconnect

from app import db
from app.models import User, Product, Shop, Conversation, Message, ChatStatistics
from app.models import AgentStatus, TransferRecord, InternalNote, ChatOrder, Order, OrderItem
from app.chat import socketio
from app.chat.nlp import extract_keywords, recommend_products


def _get_user():
    """获取当前登录用户，未登录返回 None"""
    uid = session.get('user_id')
    if not uid:
        return None
    return db.session.get(User, uid)


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ==================== 连接管理 ====================

@socketio.on('connect')
def handle_connect():
    user = _get_user()
    if not user:
        return False
    # 加入该用户所有活跃会话的房间
    convs = Conversation.query.filter(
        db.or_(Conversation.user_id == user.id, Conversation.seller_id == user.id),
        Conversation.is_active == True
    ).all()
    for c in convs:
        join_room(str(c.id))
    # 加入个人通知房间
    join_room(f"user_{user.id}")
    emit('connected', {'user_id': user.id})


@socketio.on('disconnect')
def handle_disconnect():
    pass


# ==================== 会话 ====================

@socketio.on('join')
def handle_join(data):
    user = _get_user()
    if not user:
        return
    cid = int(data.get('conversation_id', 0))
    conv = db.session.get(Conversation, cid)
    if not conv or (conv.user_id != user.id and conv.seller_id != user.id):
        return
    join_room(str(cid))
    emit('joined', {'conversation_id': cid}, to=str(cid))


@socketio.on('leave')
def handle_leave(data):
    cid = int(data.get('conversation_id', 0))
    leave_room(str(cid))


# ==================== 消息 ====================

@socketio.on('send_message')
def handle_send_message(data):
    user = _get_user()
    if not user:
        emit('error', {'code': 'AUTH', 'message': '请先登录'})
        return

    cid = int(data.get('conversation_id', 0))
    msg_type = data.get('msg_type', 'text')
    content = str(data.get('content', ''))[:5000]
    extra_data = data.get('extra_data', {})
    client_msg_id = data.get('client_msg_id', str(uuid.uuid4()))

    conv = db.session.get(Conversation, cid)
    if not conv or (conv.user_id != user.id and conv.seller_id != user.id):
        emit('error', {'code': 'FORBIDDEN', 'message': '无权在此会话发消息'})
        return

    if msg_type not in ('text', 'image', 'product_card', 'order_card', 'link') and content.strip():
        pass  # 允许所有已知类型通过
    if msg_type == 'text' and not content.strip():
        return

    # 消息去重
    existing = Message.query.filter_by(
        conversation_id=cid, sender_id=user.id, client_msg_id=client_msg_id
    ).first()
    if existing:
        emit('message_ack', {
            'client_msg_id': client_msg_id, 'status': 'sent',
            'server_id': existing.id, 'sequence_id': existing.sequence_id
        })
        return

    # 计算下一个 sequence_id
    last_msg = Message.query.filter_by(conversation_id=cid).order_by(
        Message.sequence_id.desc()).first()
    next_seq = (last_msg.sequence_id + 1) if last_msg else 1

    now_str = _now()
    msg = Message(
        conversation_id=cid, sender_id=user.id, msg_type=msg_type,
        content=content, extra_data=json.dumps(extra_data, ensure_ascii=False),
        sequence_id=next_seq, status='sent', client_msg_id=client_msg_id,
        created_at=now_str
    )
    db.session.add(msg)

    # 更新会话预览
    conv.last_message = content[:100] if msg_type == 'text' else f'[{msg_type}]'
    conv.last_message_time = now_str
    conv.last_sender_id = user.id
    conv.is_active = True

    db.session.commit()

    # 更新聊天统计
    _update_statistics(conv, user.id)

    # 发送确认给发送方
    emit('message_ack', {
        'client_msg_id': client_msg_id, 'status': 'sent',
        'server_id': msg.id, 'sequence_id': msg.sequence_id
    })

    # 广播新消息给会话房间
    msg_data = {
        'id': msg.id, 'conversation_id': cid, 'sender_id': user.id,
        'sender_name': user.nickname or user.username,
        'sender_avatar': user.avatar,
        'msg_type': msg_type, 'content': content,
        'extra_data': extra_data, 'sequence_id': msg.sequence_id,
        'status': msg.status, 'is_read': msg.is_read,
        'client_msg_id': client_msg_id, 'created_at': msg.created_at
    }
    emit('new_message', msg_data, to=str(cid))

    # 推送未读数更新给接收方
    recipient_id = conv.seller_id if user.id == conv.user_id else conv.user_id
    total_unread = _count_unread(recipient_id)
    emit('unread_update', {
        'total_unread': total_unread,
        'conversation_id': cid
    }, to=f"user_{recipient_id}")


def _update_statistics(conv, sender_id):
    """更新每日聊天统计"""
    today = datetime.now().strftime("%Y-%m-%d")

    if sender_id == conv.user_id:
        # 用户发送消息 → 记录咨询
        stats = ChatStatistics.query.filter_by(seller_id=conv.seller_id, date=today).first()
        if not stats:
            stats = ChatStatistics(seller_id=conv.seller_id, date=today)
            db.session.add(stats)
        stats.inquiry_count += 1

        # 计算平均首次回复时间
        seller_msgs = Message.query.filter_by(
            conversation_id=conv.id, sender_id=conv.seller_id
        ).order_by(Message.sequence_id.asc()).first()
        if seller_msgs:
            user_first = Message.query.filter_by(
                conversation_id=conv.id, sender_id=conv.user_id
            ).order_by(Message.sequence_id.asc()).first()
            if user_first:
                try:
                    t1 = datetime.strptime(user_first.created_at, "%Y-%m-%d %H:%M:%S")
                    t2 = datetime.strptime(seller_msgs.created_at, "%Y-%m-%d %H:%M:%S")
                    diff = int((t2 - t1).total_seconds())
                    if diff > 0 and diff < 86400:
                        if stats.avg_first_response_seconds == 0:
                            stats.avg_first_response_seconds = diff
                        else:
                            stats.avg_first_response_seconds = int(
                                (stats.avg_first_response_seconds + diff) / 2)
                except (ValueError, TypeError):
                    pass
    else:
        # 商家回复 → 记录响应
        stats = ChatStatistics.query.filter_by(seller_id=sender_id, date=today).first()
        if not stats:
            stats = ChatStatistics(seller_id=sender_id, date=today)
            db.session.add(stats)
        stats.response_count += 1

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()


def _count_unread(user_id):
    """统计某用户的所有未读消息数"""
    count = 0
    convs = Conversation.query.filter(
        db.or_(Conversation.user_id == user_id, Conversation.seller_id == user_id)
    ).all()
    for c in convs:
        unread = Message.query.filter_by(
            conversation_id=c.id, is_read=False
        ).filter(Message.sender_id != user_id).count()
        count += unread
    return count


# ==================== 已读 ====================

@socketio.on('mark_read')
def handle_mark_read(data):
    user = _get_user()
    if not user:
        return
    cid = int(data.get('conversation_id', 0))
    message_ids = data.get('message_ids', [])

    if not message_ids:
        return

    now_str = _now()
    updated_ids = []
    for mid in message_ids:
        msg = db.session.get(Message, mid)
        if msg and msg.conversation_id == cid and msg.sender_id != user.id and not msg.is_read:
            msg.is_read = True
            msg.read_at = now_str
            updated_ids.append(mid)

    db.session.commit()

    if updated_ids:
        emit('read_receipt', {
            'conversation_id': cid, 'reader_id': user.id,
            'message_ids': updated_ids, 'read_at': now_str
        }, to=str(cid))

    # 推送更新后的未读数给阅读者本人
    total_unread = _count_unread(user.id)
    emit('unread_update', {
        'total_unread': total_unread,
        'conversation_id': cid
    }, to=f"user_{user.id}")


@socketio.on('mark_conversation_read')
def handle_mark_conversation_read(data):
    """将会话中所有对方发送的未读消息标记为已读"""
    user = _get_user()
    if not user:
        return
    cid = int(data.get('conversation_id', 0))
    conv = db.session.get(Conversation, cid)
    if not conv or (conv.user_id != user.id and conv.seller_id != user.id):
        return

    now_str = _now()
    unread_msgs = Message.query.filter_by(
        conversation_id=cid, is_read=False
    ).filter(Message.sender_id != user.id).all()

    updated_ids = []
    for msg in unread_msgs:
        msg.is_read = True
        msg.read_at = now_str
        updated_ids.append(msg.id)

    db.session.commit()

    if updated_ids:
        emit('read_receipt', {
            'conversation_id': cid, 'reader_id': user.id,
            'message_ids': updated_ids, 'read_at': now_str
        }, to=str(cid))

    # 推送更新后的未读数给阅读者本人
    total_unread = _count_unread(user.id)
    emit('unread_update', {
        'total_unread': total_unread,
        'conversation_id': cid
    }, to=f"user_{user.id}")


# ==================== 历史记录 ====================

@socketio.on('fetch_history')
def handle_fetch_history(data):
    user = _get_user()
    if not user:
        return
    cid = int(data.get('conversation_id', 0))
    before_seq = data.get('before_seq')  # None = 最新
    limit = min(int(data.get('limit', 50)), 100)

    conv = db.session.get(Conversation, cid)
    if not conv or (conv.user_id != user.id and conv.seller_id != user.id):
        return

    query = Message.query.filter_by(conversation_id=cid)
    if before_seq is not None:
        query = query.filter(Message.sequence_id < int(before_seq))
    query = query.order_by(Message.sequence_id.desc()).limit(limit + 1)

    messages = query.all()
    has_more = len(messages) > limit
    messages = messages[:limit]

    sender_ids = set(m.sender_id for m in messages)
    senders = {}
    for sid in sender_ids:
        u = db.session.get(User, sid)
        if u:
            senders[sid] = {'name': u.nickname or u.username, 'avatar': u.avatar}

    result = [{
        'id': m.id, 'conversation_id': m.conversation_id, 'sender_id': m.sender_id,
        'sender_name': senders.get(m.sender_id, {}).get('name', ''),
        'sender_avatar': senders.get(m.sender_id, {}).get('avatar', ''),
        'msg_type': m.msg_type, 'content': m.content,
        'extra_data': json.loads(m.extra_data) if m.extra_data else {},
        'sequence_id': m.sequence_id, 'status': m.status,
        'is_read': m.is_read, 'read_at': m.read_at,
        'client_msg_id': m.client_msg_id, 'created_at': m.created_at
    } for m in reversed(messages)]  # 倒序为时间正序

    emit('history_response', {
        'conversation_id': cid, 'messages': result,
        'has_more': has_more, 'before_seq': before_seq
    })


# ==================== 商品推荐 ====================

@socketio.on('fetch_recommendations')
def handle_fetch_recommendations(data):
    user = _get_user()
    if not user:
        return
    cid = int(data.get('conversation_id', 0))
    conv = db.session.get(Conversation, cid)
    if not conv:
        return

    # 获取最近 10 条消息提取关键词
    recent = Message.query.filter_by(
        conversation_id=cid, msg_type='text'
    ).order_by(Message.sequence_id.desc()).limit(10).all()
    texts = [m.content for m in recent]
    keywords = extract_keywords(texts)

    # 推荐该商家店铺的商品
    seller_id = conv.seller_id
    products = recommend_products(keywords, seller_id=seller_id, limit=5)

    emit('recommendations', {
        'conversation_id': cid,
        'keywords': [kw[0] for kw in keywords],
        'products': [{
            'id': p.id, 'name': p.name, 'price': p.price,
            'img': p.img, 'intro': (p.intro or '')[:80],
            'shop_id': p.shop_id
        } for p in products]
    })


# ==================== 正在输入 ====================

@socketio.on('typing')
def handle_typing(data):
    user = _get_user()
    if not user:
        return
    cid = int(data.get('conversation_id', 0))
    is_typing = bool(data.get('is_typing', False))
    emit('typing_indicator', {
        'conversation_id': cid, 'user_id': user.id,
        'user_name': user.nickname or user.username, 'is_typing': is_typing
    }, to=str(cid), include_sender=False)


# ==================== 订单卡片 ====================

@socketio.on('send_order_card')
def handle_send_order_card(data):
    user = _get_user()
    if not user:
        return
    cid = int(data.get('conversation_id', 0))
    order_id = int(data.get('order_id', 0))

    conv = db.session.get(Conversation, cid)
    if not conv or (conv.user_id != user.id and conv.seller_id != user.id):
        emit('error', {'code': 'FORBIDDEN', 'message': '无权操作'})
        return

    o = db.session.get(Order, order_id)
    if not o:
        emit('error', {'code': 'NOT_FOUND', 'message': '订单不存在'})
        return

    items = [{'id': item.id, 'name': item.name, 'price': item.price,
              'quantity': item.quantity, 'img': item.img} for item in o.order_items]

    extra_data = json.dumps({
        'order_id': o.id, 'order_price': o.order_price, 'status': o.status,
        'create_time': o.create_time, 'items': items
    }, ensure_ascii=False)

    now_str = _now()
    last_msg = Message.query.filter_by(conversation_id=cid).order_by(
        Message.sequence_id.desc()).first()
    next_seq = (last_msg.sequence_id + 1) if last_msg else 1

    msg = Message(conversation_id=cid, sender_id=user.id, msg_type='order_card',
                  content=f'订单 #{o.id}', extra_data=extra_data,
                  sequence_id=next_seq, status='sent', created_at=now_str)
    db.session.add(msg)
    conv.last_message = f'[订单] #{o.id}'
    conv.last_message_time = now_str
    conv.last_sender_id = user.id
    db.session.commit()

    emit('new_message', {
        'id': msg.id, 'conversation_id': cid, 'sender_id': user.id,
        'sender_name': user.nickname or user.username, 'sender_avatar': user.avatar,
        'msg_type': 'order_card', 'content': f'订单 #{o.id}',
        'extra_data': json.loads(extra_data), 'sequence_id': msg.sequence_id,
        'status': msg.status, 'is_read': False, 'client_msg_id': msg.client_msg_id,
        'created_at': msg.created_at
    }, to=str(cid))


@socketio.on('order_action')
def handle_order_action(data):
    user = _get_user()
    if not user:
        return
    order_id = int(data.get('order_id', 0))
    action = data.get('action', '')
    order = db.session.get(Order, order_id)
    if not order:
        emit('error', {'code': 'NOT_FOUND', 'message': '订单不存在'})
        return
    now_str = _now()
    if action == 'cancel':
        if order.status not in ('待确认',):
            emit('error', {'code': 'INVALID', 'message': '当前状态不可取消'})
            return
        order.status = '已取消'
        order.cancel_reason = '用户主动取消'
        # 恢复库存
        for item in order.order_items:
            product = db.session.get(Product, item.product_id)
            if product:
                product.stock += item.quantity
    elif action == 'confirm':
        if order.status not in ('已发货',):
            emit('error', {'code': 'INVALID', 'message': '当前状态不可确认收货'})
            return
        order.status = '已完成'
    else:
        emit('error', {'code': 'INVALID', 'message': '无效操作'})
        return
    db.session.commit()
    # 通知会话房间内所有人
    cid = int(data.get('conversation_id', 0))
    emit('order_status_update', {
        'order_id': order_id, 'status': order.status, 'action': action,
        'updated_at': now_str
    }, to=str(cid))


# ==================== 聊天内下单 ====================

@socketio.on('create_chat_order')
def handle_create_chat_order(data):
    user = _get_user()
    if not user:
        emit('error', {'code': 'AUTH', 'message': '请先登录'})
        return
    cid = int(data.get('conversation_id', 0))
    product_id = int(data.get('product_id', 0))
    quantity = int(data.get('quantity', 1))
    spec = data.get('spec', '')

    product = db.session.get(Product, product_id)
    if not product or product.status != '上架':
        emit('error', {'code': 'INVALID', 'message': '商品不可购买'})
        return
    if product.stock < quantity:
        emit('error', {'code': 'STOCK', 'message': '库存不足'})
        return

    conv = db.session.get(Conversation, cid)
    if not conv:
        emit('error', {'code': 'INVALID', 'message': '会话不存在'})
        return

    total_price = product.price * quantity
    now_str = _now()

    order = Order(user_id=user.id, order_price=total_price,
                  create_time=now_str, status='待确认')
    db.session.add(order)
    db.session.flush()

    item = OrderItem(order_id=order.id, user_id=user.id, product_id=product.id,
                     name=product.name, price=product.price, quantity=quantity,
                     img=product.img or '')
    db.session.add(item)

    spec_str = json.dumps(spec, ensure_ascii=False) if isinstance(spec, dict) else str(spec)
    chat_order = ChatOrder(conversation_id=cid, customer_id=user.id,
                           seller_id=conv.seller_id, product_id=product.id,
                           quantity=quantity, spec=spec_str,
                           total_price=total_price, status='pending',
                           main_order_id=order.id)
    db.session.add(chat_order)
    product.stock -= quantity
    db.session.commit()

    # 发送订单确认给发起方
    emit('order_created', {
        'chat_order_id': chat_order.id, 'order_id': order.id,
        'total_price': total_price
    })

    # 广播订单卡片到会话房间
    items = [{'id': item.id, 'name': item.name, 'price': item.price,
              'quantity': item.quantity, 'img': item.img}]
    extra_data = json.dumps({
        'order_id': order.id, 'order_price': order.order_price,
        'status': order.status, 'create_time': order.create_time, 'items': items
    }, ensure_ascii=False)

    last_msg = Message.query.filter_by(conversation_id=cid).order_by(
        Message.sequence_id.desc()).first()
    next_seq = (last_msg.sequence_id + 1) if last_msg else 1

    msg = Message(conversation_id=cid, sender_id=user.id, msg_type='order_card',
                  content=f'订单 #{order.id}', extra_data=extra_data,
                  sequence_id=next_seq, status='sent', created_at=now_str)
    db.session.add(msg)
    conv.last_message = f'[订单] #{order.id}'
    conv.last_message_time = now_str
    conv.last_sender_id = user.id
    db.session.commit()

    emit('new_message', {
        'id': msg.id, 'conversation_id': cid, 'sender_id': user.id,
        'sender_name': user.nickname or user.username, 'sender_avatar': user.avatar,
        'msg_type': 'order_card', 'content': f'订单 #{order.id}',
        'extra_data': json.loads(extra_data), 'sequence_id': msg.sequence_id,
        'status': msg.status, 'is_read': False, 'client_msg_id': msg.client_msg_id,
        'created_at': msg.created_at
    }, to=str(cid))


@socketio.on('mock_payment')
def handle_mock_payment(data):
    user = _get_user()
    if not user:
        return
    chat_order_id = int(data.get('chat_order_id', 0))
    co = db.session.get(ChatOrder, chat_order_id)
    if not co or co.customer_id != user.id:
        emit('error', {'code': 'FORBIDDEN', 'message': '无权操作'})
        return
    now_str = _now()
    co.status = 'paid'
    co.updated_at = now_str
    if co.main_order_id:
        o = db.session.get(Order, co.main_order_id)
        if o:
            o.status = '已确认'
    db.session.commit()
    cid = int(data.get('conversation_id', 0))
    emit('order_status_update', {
        'chat_order_id': chat_order_id, 'order_id': co.main_order_id,
        'status': '已确认', 'action': 'paid', 'updated_at': now_str
    }, to=str(cid))


# ==================== 多客服协作 ====================

@socketio.on('agent_heartbeat')
def handle_agent_heartbeat(data):
    user = _get_user()
    if not user or user.role != 'seller':
        return
    now_str = _now()
    agent = AgentStatus.query.filter_by(seller_id=user.id).first()
    if not agent:
        agent = AgentStatus(seller_id=user.id, status='online')
        db.session.add(agent)
    if agent.status == 'offline':
        agent.status = 'online'
    agent.last_heartbeat = now_str
    agent.updated_at = now_str
    # 统计活跃会话数
    active_count = Conversation.query.filter_by(seller_id=user.id, is_active=True).count()
    agent.active_sessions = active_count
    db.session.commit()
    emit('agent_heartbeat_ack', {'status': agent.status, 'active_sessions': active_count})


@socketio.on('transfer_request')
def handle_transfer_request(data):
    user = _get_user()
    if not user or user.role != 'seller':
        return
    cid = int(data.get('conversation_id', 0))
    to_agent_id = int(data.get('to_agent_id', 0))
    reason = data.get('reason', '')

    conv = db.session.get(Conversation, cid)
    if not conv or conv.seller_id != user.id:
        emit('error', {'code': 'FORBIDDEN', 'message': '无权转接此会话'})
        return

    to_user = db.session.get(User, to_agent_id)
    if not to_user or to_user.role != 'seller':
        emit('error', {'code': 'INVALID', 'message': '目标客服无效'})
        return

    tr = TransferRecord(conversation_id=cid, from_agent_id=user.id,
                        to_agent_id=to_agent_id, reason=reason)
    db.session.add(tr)

    old_seller_id = conv.seller_id
    conv.seller_id = to_agent_id
    db.session.commit()

    # 通知新客服
    emit('session_transferred', {
        'conversation_id': cid,
        'from_agent_id': old_seller_id,
        'from_name': user.nickname or user.username,
        'to_agent_id': to_agent_id,
        'reason': reason
    }, to=f"user_{to_agent_id}")

    # 通知会话房间
    emit('session_transferred', {
        'conversation_id': cid,
        'to_agent_id': to_agent_id,
        'to_name': to_user.nickname or to_user.username
    }, to=str(cid))

    emit('transfer_ack', {'status': 'ok', 'transfer_id': tr.id})
