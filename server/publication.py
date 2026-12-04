"""逐款校验和上下架；不修改源价格、库存或翻译。"""
from urllib.parse import urlparse

def issues(app,c,p):
    problems=[]
    if not app.catalog_policy.eligible(p['source_category']):return ['该ERP分类不在官网展示范围，不能上架']
    if not app.has_product_name(p['code'],p['name_en']):
        problems.append('英文品名待核对：请由资料维护人员核对英文品名后更新官网资料')
    variants=c.execute('SELECT sku,color,size,price FROM variants WHERE code=?',(p['code'],)).fetchall()
    unknown=[f"{v['sku']}（{v['color']}）" for v in variants if v['price'] and v['price']>0 and app.color_name_en(v['color'],v['sku']) is None]
    if unknown:problems.append('英文规格待核对：'+ '、'.join(unknown)+'；请核对规格译文后更新官网资料')
    pictured_sizes=[]
    for v in variants:
        if v['price'] and v['price']>0 and app.color_name_en(v['color'],v['sku'])=='As Pictured':
            if v['size'] in pictured_sizes:
                problems.append('同尺码有多个图片色，客户无法区分：请补充每个图案的对应图片或可区分的规格名称')
                break
            pictured_sizes.append(v['size'])
    if not any(v['price'] and v['price']>0 for v in variants):
        problems.append('缺少有效规格或价格：请核实源产品规格和报价，更新官网资料后重试')
    try:app.ensure_image(p,c)
    except Exception as exc:
        from PIL import UnidentifiedImageError,Image
        url=urlparse(p['image_url'] or '')
        if not p['image_url']:reason='缺少产品图片：请在编辑资料中上传图片或选择 ERP 图片'
        elif url.scheme!='https' or url.hostname not in app.TRUSTED_IMAGES:reason='图片来源不支持：请在编辑资料中上传图片或重新选择 ERP 图片'
        elif isinstance(exc,(UnidentifiedImageError,Image.DecompressionBombError)):reason='图片内容无效：请上传可正常打开的产品图片'
        elif isinstance(exc,ValueError):reason='图片不符合要求：请上传不超过 8MB、4000万像素的有效产品图片'
        else:reason='图片暂时无法读取：请稍后重试，或在编辑资料中上传、重新选择图片'
        problems.append(reason)
    return problems

def apply(app,c,codes,published):
    succeeded=[];failed=[]
    for code in dict.fromkeys(codes):
        c.execute('SAVEPOINT publish_item')
        try:
            p=c.execute('SELECT * FROM products WHERE code=? AND present=1',(code,)).fetchone()
            reasons=issues(app,c,p) if p and published else []
            if not p:reasons=['产品已失效或不存在：请刷新产品列表']
            if reasons:
                c.execute('ROLLBACK TO publish_item')
                failed.append({'code':code,'name':p['name_zh'] if p else '', 'reasons':reasons})
            else:
                c.execute('UPDATE products SET published=? WHERE code=?',(int(published),code));succeeded.append(code)
            c.execute('RELEASE publish_item')
        except Exception:
            c.execute('ROLLBACK TO publish_item');c.execute('RELEASE publish_item')
            raise
    return {'ok':not failed,'succeeded':succeeded,'failed':failed}
