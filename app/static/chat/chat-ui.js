/**
 * 聊天 UI 渲染逻辑
 */
var ChatUI = {
    containerId: 'chat-messages',
    currentUserId: 0,

    init: function(options) {
        this.containerId = options.containerId || 'chat-messages';
        this.currentUserId = options.currentUserId || window.CHAT_USER_ID || 0;
        this.onProductCardClick = options.onProductCardClick || null;
    },

    renderMessage: function(msg, prepend) {
        var container = document.getElementById(this.containerId);
        if (!container) return;

        var isMine = msg.sender_id === this.currentUserId;
        var div = document.createElement('div');
        div.className = 'msg-row ' + (isMine ? 'msg-mine' : 'msg-other');
        div.setAttribute('data-msg-id', msg.id);
        div.setAttribute('data-sequence', msg.sequence_id);
        if (msg.client_msg_id) {
            div.setAttribute('data-client-id', msg.client_msg_id);
        }

        var inner = '';

        // 头像
        inner += '<div class="msg-avatar">';
        if (msg.sender_avatar) {
            inner += '<img src="/static/uploads/' + msg.sender_avatar + '" alt="">';
        } else {
            inner += '<span class="msg-avatar-placeholder">' + (msg.sender_name || '?').charAt(0) + '</span>';
        }
        inner += '</div>';

        // 消息体
        inner += '<div class="msg-body">';
        if (!isMine) {
            inner += '<div class="msg-sender-name">' + this._escapeHtml(msg.sender_name || '') + '</div>';
        }

        if (msg.msg_type === 'text') {
            inner += '<div class="msg-bubble">' + this._escapeHtml(msg.content) + '</div>';
        } else if (msg.msg_type === 'image') {
            inner += '<div class="msg-bubble msg-image">';
            inner += '<img src="/static/uploads/chat/' + msg.content + '" loading="lazy" onclick="ChatUI._expandImage(this)" style="max-width:300px;border-radius:8px;cursor:pointer;">';
            inner += '</div>';
        } else if (msg.msg_type === 'product_card') {
            inner += this._renderProductCard(msg);
        } else if (msg.msg_type === 'order_card') {
            inner += this._renderOrderCard(msg);
        } else if (msg.msg_type === 'link') {
            inner += this._renderLinkMessage(msg);
        }

        // 时间和状态
        inner += '<div class="msg-meta">';
        inner += '<span class="msg-time">' + this._formatTime(msg.created_at) + '</span>';
        if (isMine) {
            if (msg.status === 'sending') {
                inner += '<span class="msg-status sending">发送中...</span>';
            } else if (msg.status === 'failed') {
                inner += '<span class="msg-status failed">发送失败</span>';
            } else if (msg.is_read) {
                inner += '<span class="msg-status read" title="已读 ' + (msg.read_at || '') + '">已读</span>';
            } else {
                inner += '<span class="msg-status sent">已发送</span>';
            }
        }
        inner += '</div>';
        inner += '</div>'; // msg-body

        div.innerHTML = inner;

        if (prepend) {
            container.insertBefore(div, container.firstChild);
        } else {
            container.appendChild(div);
        }
    },

    renderProductCardInline: function(product) {
        return '<div class="product-card-chat" onclick="ChatUI._onProductCardClick(' + product.id + ')">' +
            '<div class="pcard-img">' +
            (product.img ? '<img src="/static/uploads/' + product.img + '" loading="lazy" alt="">' : '<span>暂无图片</span>') +
            '</div>' +
            '<div class="pcard-info">' +
            '<div class="pcard-name">' + this._escapeHtml(product.name) + '</div>' +
            '<div class="pcard-price">¥' + (product.price || 0).toFixed(2) + '</div>' +
            '<a href="/product/' + product.id + '" class="pcard-btn" onclick="event.stopPropagation()">立即购买</a>' +
            '</div>' +
            '</div>';
    },

    _renderOrderCard: function(msg) {
        var extra = msg.extra_data || {};
        var items = extra.items || [];
        var statusLabel = {'待确认': '待确认', '已确认': '已确认', '已发货': '已发货',
                           '已完成': '已完成', '已取消': '已取消'};
        var status = extra.status || '';
        var statusText = statusLabel[status] || status;
        var itemsHtml = items.map(function(item) {
            return '<div class="oc-product">' +
                '<div class="oc-product-img">' +
                (item.img ? '<img src="/static/uploads/' + item.img + '" loading="lazy" alt="">' : '<span style="color:#999;">暂无</span>') +
                '</div>' +
                '<div class="oc-product-info">' +
                '<div class="oc-name">' + ChatUI._escapeHtml(item.name) + '</div>' +
                '<div class="oc-meta">x' + item.quantity + ' &nbsp; ¥' + (item.price || 0).toFixed(2) + '</div>' +
                '</div>' +
                '</div>';
        }).join('');

        var actionsHtml = '';
        if (status === '待确认') {
            actionsHtml += '<button class="oc-btn oc-btn-danger" onclick="ChatUI._onOrderAction(event, ' + extra.order_id + ', \'cancel\')">取消订单</button>';
        } else if (status === '已发货') {
            actionsHtml += '<button class="oc-btn oc-btn-primary" onclick="ChatUI._onOrderAction(event, ' + extra.order_id + ', \'confirm\')">确认收货</button>';
        }
        actionsHtml += '<button class="oc-btn" onclick="window.open(\'/order?order_id=' + extra.order_id + '\', \'_blank\')">查看详情</button>';

        return '<div class="msg-bubble msg-order-card">' +
            '<div class="order-card-header">' +
            '<span>订单号: ' + (extra.order_id || '') + '</span>' +
            '<span class="oc-status ' + (status === '已取消' ? 'cancelled' : '') + '">' + statusText + '</span>' +
            '</div>' +
            '<div class="order-card-body">' + itemsHtml + '</div>' +
            '<div class="order-card-footer">' +
            '<span class="oc-total">订单金额: <strong>¥' + (extra.order_price || 0).toFixed(2) + '</strong></span>' +
            '</div>' +
            '<div class="order-card-actions">' + actionsHtml + '</div>' +
            '</div>';
    },

    _renderLinkMessage: function(msg) {
        var extra = msg.extra_data || {};
        var url = extra.url || msg.content || '';
        var title = extra.title || url;
        return '<div class="msg-bubble msg-link-card">' +
            '<a href="' + ChatUI._escapeHtml(url) + '" target="_blank" rel="noopener" class="link-card-link">' +
            (extra.thumb ? '<div class="link-card-thumb"><img src="' + ChatUI._escapeHtml(extra.thumb) + '" alt=""></div>' : '') +
            '<div class="link-card-info">' +
            '<div class="link-card-title">' + ChatUI._escapeHtml(title) + '</div>' +
            '<div class="link-card-url">' + ChatUI._escapeHtml(url) + '</div>' +
            '</div>' +
            '</a></div>';
    },

    _onOrderAction: function(event, orderId, action) {
        event.stopPropagation();
        if (!window.ChatClient || !window.ChatClient.socket) return;
        if (action === 'cancel' && !confirm('确定要取消此订单吗？')) return;
        if (action === 'confirm' && !confirm('确定已收到货物吗？')) return;
        var cid = window.ChatClient.currentConversationId;
        window.ChatClient.socket.emit('order_action', {
            order_id: orderId,
            action: action,
            conversation_id: cid
        });
    },

    _renderProductCard: function(msg) {
        var extra = msg.extra_data || {};
        var p = extra;
        var html = '<div class="msg-bubble msg-product-card">';
        html += '<div class="product-card-chat" data-product-id="' + (p.id || '') + '" onclick="ChatUI._onProductCardClick(' + (p.id || 0) + ')">';
        html += '<div class="pcard-img">';
        if (p.img) {
            html += '<img src="/static/uploads/' + p.img + '" loading="lazy" alt="">';
        } else {
            html += '<span style="color:#999;">暂无图片</span>';
        }
        html += '</div>';
        html += '<div class="pcard-info">';
        html += '<div class="pcard-name">' + this._escapeHtml(p.name || '') + '</div>';
        html += '<div class="pcard-price">¥' + (parseFloat(p.price) || 0).toFixed(2) + '</div>';
        html += '<a href="/product/' + (p.id || 0) + '" class="pcard-btn" onclick="event.stopPropagation()">立即购买</a>';
        html += '</div>';
        html += '</div>';
        html += '</div>';
        return html;
    },

    renderProductCardList: function(products) {
        var container = document.getElementById(this.containerId);
        if (!container) return;
        var wrapper = document.createElement('div');
        wrapper.className = 'msg-row msg-other';
        wrapper.innerHTML = '<div class="msg-avatar"><span class="msg-avatar-placeholder">推</span></div>' +
            '<div class="msg-body"><div class="msg-sender-name">商品推荐</div>' +
            '<div class="msg-bubble msg-recommendations">' +
            '<div class="recommend-list" id="recommendList">' +
            products.map(function(p) {
                return '<div class="product-card-chat" data-product-id="' + p.id + '" onclick="ChatUI._onProductCardClick(' + p.id + ')">' +
                    '<div class="pcard-img">' +
                    (p.img ? '<img src="/static/uploads/' + p.img + '" loading="lazy" alt="">' : '<span style="color:#999;">暂无图片</span>') +
                    '</div>' +
                    '<div class="pcard-info">' +
                    '<div class="pcard-name">' + ChatUI._escapeHtml(p.name) + '</div>' +
                    '<div class="pcard-price">¥' + (p.price || 0).toFixed(2) + '</div>' +
                    '<a href="/product/' + p.id + '" class="pcard-btn" onclick="event.stopPropagation()">立即购买</a>' +
                    '</div>' +
                    '</div>';
            }).join('') +
            '</div></div></div>';
        container.appendChild(wrapper);

        // 水平滚动
        var list = wrapper.querySelector('.recommend-list');
        if (list) {
            list.addEventListener('wheel', function(e) {
                if (e.deltaY !== 0) {
                    list.scrollLeft += e.deltaY;
                    e.preventDefault();
                }
            });
        }
    },

    hasMessageByClientId: function(clientMsgId) {
        var container = document.getElementById(this.containerId);
        if (!container) return false;
        return container.querySelector('[data-client-id="' + clientMsgId + '"]') !== null;
    },

    updateMessageFromServer: function(clientMsgId, serverMsg) {
        var container = document.getElementById(this.containerId);
        if (!container) return;
        var el = container.querySelector('[data-client-id="' + clientMsgId + '"]');
        if (el) {
            el.setAttribute('data-msg-id', serverMsg.id);
            el.setAttribute('data-sequence', serverMsg.sequence_id);
            var statusEl = el.querySelector('.msg-status');
            if (statusEl) {
                statusEl.className = 'msg-status sent';
                statusEl.textContent = '已发送';
            }
        }
    },

    updateMessageStatus: function(clientMsgId, statusData) {
        var container = document.getElementById(this.containerId);
        if (!container) return;
        var msgs = container.querySelectorAll('[data-client-id="' + clientMsgId + '"]');
        msgs.forEach(function(el) {
            var statusEl = el.querySelector('.msg-status');
            if (statusEl) {
                if (statusData.status === 'sent') {
                    statusEl.className = 'msg-status sent';
                    statusEl.textContent = '已发送';
                } else if (statusData.status === 'failed') {
                    statusEl.className = 'msg-status failed';
                    statusEl.textContent = '发送失败';
                }
            }
        });
    },

    updateReadStatus: function(messageIds) {
        var container = document.getElementById(this.containerId);
        if (!container) return;
        messageIds.forEach(function(mid) {
            var el = container.querySelector('[data-msg-id="' + mid + '"]');
            if (el) {
                var statusEl = el.querySelector('.msg-status');
                if (statusEl) {
                    statusEl.className = 'msg-status read';
                    statusEl.textContent = '已读';
                }
            }
        });
    },

    showTyping: function(userId, userName, isTyping) {
        var indicator = document.getElementById('typing-indicator');
        if (!indicator) return;
        if (isTyping) {
            indicator.textContent = (userName || '对方') + ' 正在输入...';
            indicator.style.display = 'block';
        } else {
            indicator.style.display = 'none';
        }
    },

    scrollToBottom: function() {
        var container = document.getElementById(this.containerId);
        if (!container) return;
        container.scrollTop = container.scrollHeight;
    },

    isAtBottom: function() {
        var container = document.getElementById(this.containerId);
        if (!container) return true;
        return container.scrollHeight - container.scrollTop - container.clientHeight < 60;
    },

    _formatTime: function(dateStr) {
        if (!dateStr) return '';
        // 兼容 ISO 格式（乐观渲染）和 "YYYY-MM-DD HH:MM:SS" 格式（服务器）
        var d = new Date(dateStr);
        if (isNaN(d.getTime())) {
            // 回退到字符串解析
            var parts = dateStr.split(' ');
            var timePart = parts.length > 1 ? parts[1] : parts[0];
            return timePart.substring(0, 5);
        }
        var hh = d.getHours().toString().padStart(2, '0');
        var mm = d.getMinutes().toString().padStart(2, '0');
        return hh + ':' + mm;
    },

    _escapeHtml: function(text) {
        var div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    },

    _expandImage: function(img) {
        var overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.85);z-index:9999;display:flex;align-items:center;justify-content:center;cursor:pointer;';
        overlay.innerHTML = '<img src="' + img.src + '" style="max-width:90vw;max-height:90vh;border-radius:8px;">';
        overlay.onclick = function() { document.body.removeChild(overlay); };
        document.body.appendChild(overlay);
    },

    _onProductCardClick: function(productId) {
        if (productId) {
            window.open('/product/' + productId, '_blank');
        }
    }
};
