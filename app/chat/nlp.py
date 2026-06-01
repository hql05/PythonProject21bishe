import re
from app.models import Product

STOP_WORDS = set([
    '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一',
    '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着',
    '没有', '看', '好', '自己', '这', '他', '她', '它', '们', '那', '些',
    '什么', '怎么', '如何', '为什么', '可以', '这个', '那个', '还是', '吗',
    '吧', '呢', '啊', '哦', '嗯', '哈', '呀', '嘛', '呗', '啦', '哇',
    '想', '买', '看看', '请问', '老板', '亲', '客服', '您好', '你好',
])


def extract_keywords(texts):
    """从消息文本列表中提取关键词，返回 [(keyword, weight), ...]"""
    try:
        import jieba
        import jieba.analyse
    except ImportError:
        return _simple_extract(texts)

    combined = ' '.join(texts)
    if not combined.strip():
        return []

    keywords = jieba.analyse.extract_tags(combined, topK=10, withWeight=True)
    result = [(w, round(s, 4)) for w, s in keywords if w not in STOP_WORDS and len(w) > 1]
    return result[:8]


def _simple_extract(texts):
    """无 jieba 时的简单关键词提取"""
    combined = ' '.join(texts)
    words = re.findall(r'[一-鿿]{2,}', combined)
    freq = {}
    for w in words:
        if w not in STOP_WORDS:
            freq[w] = freq.get(w, 0) + 1
    total = max(len(words), 1)
    return sorted([(w, round(c / total, 4)) for w, c in freq.items()],
                  key=lambda x: -x[1])[:8]


def recommend_products(keywords, seller_id=None, exclude_ids=None, limit=5):
    """根据关键词推荐商品"""
    if not keywords:
        query = Product.query.filter_by(status='上架')
        if seller_id:
            query = query.filter_by(seller_id=seller_id)
        return query.order_by(Product.id.desc()).limit(limit).all()

    keyword_terms = [kw[0] for kw in keywords]

    scored = []
    base_query = Product.query.filter_by(status='上架')
    if seller_id:
        base_query = base_query.filter_by(seller_id=seller_id)

    products = base_query.all()

    for p in products:
        if exclude_ids and p.id in exclude_ids:
            continue
        score = 0
        text = (p.name or '') + ' ' + (p.intro or '') + ' '
        if p.category:
            text += (p.category.name or '')
        text_lower = text.lower()

        for term in keyword_terms:
            if term.lower() in text_lower:
                score += 1
            if term.lower() == (p.category.name or '').lower():
                score += 2
            if term.lower() in (p.name or '').lower():
                score += 3

        if score > 0:
            scored.append((p, score))

    scored.sort(key=lambda x: -x[1])
    return [p for p, _ in scored[:limit]]
