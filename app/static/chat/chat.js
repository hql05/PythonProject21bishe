/**
 * 聊天 WebSocket 客户端核心逻辑
 */
var ChatClient = {
    socket: null,
    currentConversationId: null,
    pendingMessages: {},
    retryTimers: {},
    RETRY_INTERVALS: [3000, 5000, 10000],
    MAX_RETRIES: 3,

    init: function(conversationId, callbacks) {
        this.currentConversationId = conversationId;
        this.callbacks = callbacks || {};

        this.socket = io('/', {
            transports: ['websocket', 'polling'],
            reconnection: true,
            reconnectionAttempts: 10,
            reconnectionDelay: 2000
        });

        var self = this;

        this.socket.on('connect', function() {
            if (conversationId !== null && conversationId !== undefined) {
                self.socket.emit('join', { conversation_id: conversationId });
            }
            if (self.callbacks.onConnected) self.callbacks.onConnected();
        });

        this.socket.on('disconnect', function() {
            if (self.callbacks.onDisconnected) self.callbacks.onDisconnected();
        });

        this.socket.on('new_message', function(msg) {
            self._handleNewMessage(msg);
        });

        this.socket.on('message_ack', function(ack) {
            self._handleAck(ack);
        });

        this.socket.on('read_receipt', function(data) {
            if (self.callbacks.onReadReceipt) self.callbacks.onReadReceipt(data);
        });

        this.socket.on('history_response', function(data) {
            if (self.callbacks.onHistory) self.callbacks.onHistory(data);
        });

        this.socket.on('recommendations', function(data) {
            if (self.callbacks.onRecommendations) self.callbacks.onRecommendations(data);
        });

        this.socket.on('typing_indicator', function(data) {
            if (self.callbacks.onTyping) self.callbacks.onTyping(data);
        });

        this.socket.on('unread_update', function(data) {
            if (self.callbacks.onUnreadUpdate) self.callbacks.onUnreadUpdate(data);
        });

        this.socket.on('error', function(data) {
            console.error('Chat error:', data);
            if (self.callbacks.onError) self.callbacks.onError(data);
        });

        this.socket.on('order_status_update', function(data) {
            if (self.callbacks.onOrderStatusUpdate) self.callbacks.onOrderStatusUpdate(data);
        });

        this.socket.on('order_created', function(data) {
            if (self.callbacks.onOrderCreated) self.callbacks.onOrderCreated(data);
        });

        this.socket.on('session_transferred', function(data) {
            if (self.callbacks.onSessionTransferred) self.callbacks.onSessionTransferred(data);
        });

        this.socket.on('transfer_ack', function(data) {
            if (self.callbacks.onTransferAck) self.callbacks.onTransferAck(data);
        });

        this.socket.on('agent_heartbeat_ack', function(data) {
            if (self.callbacks.onHeartbeatAck) self.callbacks.onHeartbeatAck(data);
        });

        this.socket.on('agent_status_changed', function(data) {
            if (self.callbacks.onAgentStatusChanged) self.callbacks.onAgentStatusChanged(data);
        });

        this.socket.on('new_internal_note', function(data) {
            if (self.callbacks.onNewInternalNote) self.callbacks.onNewInternalNote(data);
        });
    },

    sendMessage: function(msgType, content, extraData, optClientMsgId) {
        var clientMsgId = optClientMsgId || 'msg_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
        var msgData = {
            conversation_id: this.currentConversationId,
            msg_type: msgType || 'text',
            content: content,
            extra_data: extraData || {},
            client_msg_id: clientMsgId
        };

        this.pendingMessages[clientMsgId] = {
            data: msgData,
            retryCount: 0,
            createdAt: Date.now()
        };

        this._emitSend(msgData);
        return clientMsgId;
    },

    _emitSend: function(msgData) {
        var self = this;
        this.socket.emit('send_message', msgData, function(response) {
            // server-side ack callback (optional)
            if (response && response.error) {
                self._handleSendError(msgData.client_msg_id, response.error);
            }
        });
    },

    _handleNewMessage: function(msg) {
        // 只处理属于当前会话的消息
        if (msg.conversation_id === this.currentConversationId) {
            if (this.callbacks.onNewMessage) {
                this.callbacks.onNewMessage(msg);
            }
            // 自动将对方的消息标记为已读
            if (msg.sender_id !== this._getMyUserId()) {
                this.markRead([msg.id]);
            }
        } else {
            // 其他会话的消息，通知外层更新列表
            if (this.callbacks.onMessageForOtherConv) {
                this.callbacks.onMessageForOtherConv(msg);
            }
        }
    },

    _handleAck: function(ack) {
        var cmid = ack.client_msg_id;
        delete this.pendingMessages[cmid];
        delete this.retryTimers[cmid];
        if (this.callbacks.onMessageSent) {
            this.callbacks.onMessageSent(cmid, ack);
        }
    },

    _handleSendError: function(clientMsgId, error) {
        var pending = this.pendingMessages[clientMsgId];
        if (!pending) return;
        pending.retryCount++;
        if (pending.retryCount <= this.MAX_RETRIES) {
            var delay = this.RETRY_INTERVALS[Math.min(pending.retryCount - 1, this.RETRY_INTERVALS.length - 1)];
            var self = this;
            this.retryTimers[clientMsgId] = setTimeout(function() {
                self._emitSend(pending.data);
            }, delay);
        } else {
            delete this.pendingMessages[clientMsgId];
            if (this.callbacks.onMessageFailed) {
                this.callbacks.onMessageFailed(clientMsgId, '发送失败，请重试');
            }
        }
    },

    markRead: function(messageIds) {
        this.socket.emit('mark_read', {
            conversation_id: this.currentConversationId,
            message_ids: messageIds
        });
    },

    markConversationRead: function() {
        this.socket.emit('mark_conversation_read', {
            conversation_id: this.currentConversationId
        });
    },

    fetchHistory: function(beforeSeq, limit) {
        this.socket.emit('fetch_history', {
            conversation_id: this.currentConversationId,
            before_seq: beforeSeq || null,
            limit: limit || 50
        });
    },

    fetchRecommendations: function() {
        this.socket.emit('fetch_recommendations', {
            conversation_id: this.currentConversationId
        });
    },

    sendTyping: function(isTyping) {
        this.socket.emit('typing', {
            conversation_id: this.currentConversationId,
            is_typing: isTyping
        });
    },

    sendOrderCard: function(orderId) {
        this.socket.emit('send_order_card', {
            conversation_id: this.currentConversationId,
            order_id: orderId
        });
    },

    createChatOrder: function(productId, quantity, spec) {
        this.socket.emit('create_chat_order', {
            conversation_id: this.currentConversationId,
            product_id: productId,
            quantity: quantity || 1,
            spec: spec || ''
        });
    },

    mockPayment: function(chatOrderId) {
        this.socket.emit('mock_payment', {
            conversation_id: this.currentConversationId,
            chat_order_id: chatOrderId
        });
    },

    sendAgentHeartbeat: function() {
        this.socket.emit('agent_heartbeat', {});
    },

    requestTransfer: function(toAgentId, reason) {
        this.socket.emit('transfer_request', {
            conversation_id: this.currentConversationId,
            to_agent_id: toAgentId,
            reason: reason || ''
        });
    },

    disconnect: function() {
        if (this.socket) {
            this.socket.disconnect();
        }
    },

    _getMyUserId: function() {
        return window.CHAT_USER_ID || 0;
    },

    _getMyUserName: function() {
        return window.CHAT_USER_NAME || '';
    },

    _getMyAvatar: function() {
        return window.CHAT_USER_AVATAR || '';
    }
};
