/**
 * 聊天内下单 UI 模块
 */
var ChatOrder = {
    conversationId: null,
    shopId: null,

    init: function(options) {
        this.conversationId = options.conversationId;
        this.shopId = options.shopId;
    },

    showProductPicker: function() {
        var panel = document.getElementById('miniOrderPanel');
        if (!panel) return;
        panel.innerHTML = '<div class="mini-order-header">' +
            '<span>选择商品</span>' +
            '<div style="display:flex;gap:8px;">' +
            '<input type="text" id="productSearchInput" placeholder="搜索商品..." oninput="ChatOrder.searchProducts()" style="flex:1;border:1px solid var(--border-color, #e0e0e0);border-radius:16px;padding:6px 12px;font-size:13px;outline:none;">' +
            '<button onclick="ChatOrder.closePanel()" style="background:none;border:none;cursor:pointer;font-size:18px;">✕</button>' +
            '</div>' +
            '</div>' +
            '<div class="mini-order-body" id="productPickerList" style="max-height:280px;overflow-y:auto;"></div>';
        panel.classList.add('active');
        this.searchProducts();
    },

    searchProducts: function() {
        var input = document.getElementById('productSearchInput');
        var q = input ? input.value : '';
        var self = this;
        var url = '/chat/products/search?shop_id=' + (this.shopId || '') + '&q=' + encodeURIComponent(q);
        fetch(url)
            .then(function(r) { return r.json(); })
            .then(function(products) {
                var list = document.getElementById('productPickerList');
                if (!list) return;
                if (!products.length) {
                    list.innerHTML = '<div style="text-align:center;color:#999;padding:20px;">暂无商品</div>';
                    return;
                }
                list.innerHTML = products.map(function(p) {
                    return '<div class="order-product-item" onclick="ChatOrder.showOrderForm(' +
                        JSON.stringify(p.id) + ', ' + JSON.stringify(JSON.stringify(p)) + ')">' +
                        '<div class="opi-img">' +
                        (p.img ? '<img src="/static/uploads/' + p.img + '" alt="">' : '<span>暂无</span>') +
                        '</div>' +
                        '<div class="opi-info">' +
                        '<div class="opi-name">' + ChatUI._escapeHtml(p.name) + '</div>' +
                        '<div class="opi-price">¥' + (p.price || 0).toFixed(2) +
                        ' <span style="font-size:11px;color:#999;">库存: ' + p.stock + '</span></div>' +
                        '</div>' +
                        '</div>';
                }).join('');
            });
    },

    showOrderForm: function(productId, productStr) {
        var product = typeof productStr === 'string' ? JSON.parse(productStr) : productStr;
        var panel = document.getElementById('miniOrderPanel');
        if (!panel) return;
        var self = this;
        panel.innerHTML = '<div class="mini-order-header">' +
            '<span>确认下单</span>' +
            '<button onclick="ChatOrder.showProductPicker()" style="background:none;border:none;cursor:pointer;font-size:18px;">✕</button>' +
            '</div>' +
            '<div class="mini-order-body">' +
            '<div class="order-form-product">' +
            '<div class="opi-img"><img src="' + (product.img ? '/static/uploads/' + product.img : '') + '" alt=""></div>' +
            '<div class="opi-info">' +
            '<div class="opi-name">' + ChatUI._escapeHtml(product.name) + '</div>' +
            '<div class="opi-price">¥' + (product.price || 0).toFixed(2) + '</div>' +
            '</div>' +
            '</div>' +
            '<div class="qty-stepper">' +
            '<span style="font-size:14px;">数量:</span>' +
            '<button onclick="ChatOrder._changeQty(-1)">−</button>' +
            '<span class="qty-value" id="orderQty">1</span>' +
            '<button onclick="ChatOrder._changeQty(1)">+</button>' +
            '<span style="font-size:12px;color:#999;margin-left:8px;">库存: ' + product.stock + '</span>' +
            '</div>' +
            '<div style="margin-top:12px;font-size:14px;">合计: <strong style="color:#e74c3c;font-size:18px;" id="orderTotal">¥' + (product.price || 0).toFixed(2) + '</strong></div>' +
            '<button class="btn-mock-pay" onclick="ChatOrder._submitOrder(' + productId + ', ' + product.price + ', ' + product.stock + ')">模拟支付下单</button>' +
            '</div>';
        this._currentProduct = product;
        this._currentQty = 1;
    },

    _currentProduct: null,
    _currentQty: 1,

    _changeQty: function(delta) {
        var qty = this._currentQty + delta;
        var maxStock = this._currentProduct ? this._currentProduct.stock : 99;
        if (qty < 1 || qty > maxStock) return;
        this._currentQty = qty;
        var qtyEl = document.getElementById('orderQty');
        var totalEl = document.getElementById('orderTotal');
        if (qtyEl) qtyEl.textContent = qty;
        if (totalEl && this._currentProduct) {
            totalEl.textContent = '¥' + (this._currentProduct.price * qty).toFixed(2);
        }
    },

    _submitOrder: function(productId, price, maxStock) {
        var qty = this._currentQty;
        if (qty < 1 || qty > maxStock) return;
        if (!window.ChatClient || !window.ChatClient.socket) {
            alert('聊天连接未建立，请刷新页面');
            return;
        }
        window.ChatClient.createChatOrder(productId, qty, {});
        this.closePanel();
    },

    closePanel: function() {
        var panel = document.getElementById('miniOrderPanel');
        if (panel) {
            panel.classList.remove('active');
            panel.innerHTML = '';
        }
    },

    onOrderCreated: function(data) {
        alert('下单成功！订单号: ' + data.order_id + '\n金额: ¥' + data.total_price.toFixed(2));
    }
};
