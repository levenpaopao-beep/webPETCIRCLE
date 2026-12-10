"""官网候选范围与VIP私密款统一权限。"""
import re
CUSTOM={'客人定制款','客户定制款','加加宠物','加加定制款','加加定做款'}
CLEARANCE={'清仓产品','15元','12元','8元','5元'}
FINISHED={'2026年秋冬','婚纱礼服','成衣刺绣','圣诞衣服','牛仔','圆领衫&卫衣&带帽衫','外套马甲','变身装','毛衣','光板','情人节衣服','打底衫&睡衣&居家服','万圣节衣服','四脚&背带裤','2026春夏','2027春夏','棉衣厚款','帽子','春夏裙子','生理裤','春夏薄款','新年款','三角巾&围嘴','秋冬裙子','宝宝家居','雨衣','圣诞饰品','浴巾','万圣节饰品','门廊鹅','头纱','情人节饰品','情人节款','饰品','清仓产品','15元','12元','8元','5元'}
EXCLUDED={'毛绒玩具','库存玩具','外购玩具','布料','杂','甜心','牵引绳','项圈&项链','项圈及项链','辅料','赠品','杂款混发','加加成品','头饰&发夹','头饰及发夹','烫画片','绣花','眼镜&墨镜','眼镜及墨镜'}
def parts(category):return {p.strip() for p in str(category or '').split('/') if p.strip()}
def private(category):return bool(parts(category)&CUSTOM)
def clearance(category,category_ids=None):return bool(parts(category)&CLEARANCE) or ('clearance' in set(category_ids or ()))
def price_login_required(category,category_ids=None):return clearance(category,category_ids)
def eligible(category):
    values=parts(category)
    return bool(values&(FINISHED|CUSTOM)) and not bool(values&EXCLUDED) and not any(re.search('辅料|布料|面料|耗材|包装|烫画片',p) for p in values)
def vip(user):
    return bool(user and (user['role']=='admin' or ('is_vip' in user.keys() and user['is_vip']==1)))
def bind(c):
    c.create_function('site_eligible',1,lambda value:int(eligible(value)),deterministic=True)
    c.create_function('site_private',1,lambda value:int(private(value)),deterministic=True)
def visibility_sql(user=None,admin=False):
    return 'site_eligible(source_category)=1'+('' if admin or vip(user) else ' AND site_private(source_category)=0')
def can_view(product,user=None,admin=False):
    return bool(product and product['present'] and eligible(product['source_category']) and (admin or (product['published'] and (not private(product['source_category']) or vip(user)))))
def ensure_custom_category(c):
    c.execute("INSERT OR IGNORE INTO categories(id,zh,en,position,active,parent_id) SELECT 'vip-custom','客户定制款','Customer Custom Styles',coalesce(max(position),0)+1,1,'' FROM categories")
    return 'vip-custom'
