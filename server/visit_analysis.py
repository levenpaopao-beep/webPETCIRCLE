"""将一次IP访问按已确认身份分开；不把IP历史倒推为某个客户。"""
import json
from pathlib import Path
from server.visit_records import readonly,query_options,report as legacy_report,normalize_ip
from server.visit_bots import LEGACY_BOT_IP_SQL,LEGACY_BOT_REASON

def _base_cte(has_tags):
 ai_cond="EXISTS(SELECT 1 FROM traffic_tags t WHERE t.ip=i.ip AND t.kind='ai' AND t.stamp BETWEEN i.session_start AND i.session_end)" if has_tags else "0"
 bot_cond=(f"EXISTS(SELECT 1 FROM traffic_tags t WHERE t.ip=i.ip AND t.kind='bot' AND t.stamp BETWEEN i.session_start AND i.session_end) OR {LEGACY_BOT_IP_SQL}") if has_tags else LEGACY_BOT_IP_SQL
 ai_reason="(SELECT group_concat(DISTINCT label) FROM traffic_tags t WHERE t.ip=i.ip AND t.kind='ai' AND t.stamp BETWEEN i.session_start AND i.session_end)" if has_tags else "''"
 bot_reason=(f"COALESCE((SELECT group_concat(DISTINCT label) FROM traffic_tags t WHERE t.ip=i.ip AND t.kind='bot' AND t.stamp BETWEEN i.session_start AND i.session_end),'{LEGACY_BOT_REASON}')") if has_tags else f"'{LEGACY_BOT_REASON}'"
 return f'''WITH identities AS (
 SELECT s.id,s.ip,COALESCE(min(e.stamp),s.started) started,COALESCE(max(e.stamp),s.last_seen) last_seen,s.started session_start,s.last_seen session_end,v.country,COALESCE(e.actor,0) actor,
 COALESCE(e.role,'unknown') role,COALESCE(max(e.label),'') label,CASE WHEN e.role='guest' THEN e.browser ELSE '' END browser,count(e.id) page_count,
 sum(CASE WHEN e.page='商品详情' AND e.details LIKE '%"code"%' THEN 1 ELSE 0 END) product_count
 FROM visits s JOIN visitors v ON v.ip=s.ip
 LEFT JOIN page_events e ON e.ip=s.ip AND e.stamp BETWEEN s.started AND s.last_seen
 GROUP BY s.id,COALESCE(e.actor,0),COALESCE(e.role,'unknown'),CASE WHEN e.role='guest' THEN e.browser ELSE '' END
), classified AS (
 SELECT i.*,CASE WHEN role='admin' OR (role='guest' AND EXISTS(
 SELECT 1 FROM page_events g JOIN page_events a ON a.browser=g.browser AND a.role='admin'
 WHERE g.browser<>'' AND g.browser=i.browser AND g.ip=i.ip AND g.actor=0 AND g.stamp BETWEEN i.started AND i.last_seen)) OR EXISTS(SELECT 1 FROM own_ips o WHERE o.ip=i.ip) THEN 'own'
 WHEN EXISTS(SELECT 1 FROM signals x WHERE x.ip=i.ip AND x.stamp BETWEEN i.session_start AND i.session_end) THEN 'suspect'
 WHEN {ai_cond} THEN 'ai'
 WHEN {bot_cond} THEN 'bot'
 ELSE 'customer' END category,
 CASE WHEN EXISTS(SELECT 1 FROM signals x WHERE x.ip=i.ip AND x.stamp BETWEEN i.session_start AND i.session_end) THEN COALESCE((SELECT group_concat(DISTINCT reason) FROM signals x WHERE x.ip=i.ip AND x.stamp BETWEEN i.session_start AND i.session_end),'')
 WHEN {ai_cond} THEN COALESCE({ai_reason},'')
 WHEN {bot_cond} THEN COALESCE({bot_reason},'')
 ELSE '' END reason
 FROM identities i
), numbered AS (
 SELECT *,row_number() OVER(PARTITION BY CASE WHEN actor>0 THEN 'account:'||actor ELSE 'ip:'||ip END ORDER BY started,id) ordinal
 FROM classified
) '''

BASE=_base_cte(True)

def report(path,q):
 options=query_options(q);category=q.get('category',['customer'])[0];view=q.get('view',['ip'])[0];has_pages=q.get('hasPages',[''])[0];has_products=q.get('hasProducts',[''])[0]
 if category not in ['customer','ai','bot','own','suspect'] or view not in ['ip','customer']:raise ValueError('请选择有效访问分类')
 if has_pages not in ['','0','1']:raise ValueError('请选择有效的页面浏览筛选')
 if has_products not in ['','0','1']:raise ValueError('请选择有效的商品浏览筛选')
 # Keep compatibility with the existing private history, and report incomplete migration explicitly.
 data=legacy_report(path,{'pageSize':[str(options['pageSize'])]})
 data.update(visitors=[],visits=[],category=category,view=view,hasPages=has_pages=='1',hasProducts=has_products=='1')
 if not data['available']:return data
 with readonly(path) as c:
  if not c.execute("SELECT 1 FROM sqlite_master WHERE name='page_events'").fetchone():
   data.update(available=False);return data
  base_sql=_base_cte(bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='traffic_tags'").fetchone()))
  where=['category=?'];args=[category]
  for key,op in [('start','>='),('end','<')]:
   if options[key] is not None:where.append('started'+op+'?');args.append(options[key])
  if options['ip']:where.append('ip LIKE ?');args.append('%'+options['ip']+'%')
  if options['country']:where.append('country=?');args.append('' if options['country']=='unknown' else options['country'])
  if view=='customer':where.append("role='customer' AND actor>0")
  if has_pages=='1':where.append('page_count>0')
  if has_products=='1':where.append('product_count>0')
  actor=q.get('actor',[''])[0]
  if actor:
   if not actor.isdigit() or int(actor)<=0:raise ValueError('请选择有效客户')
   where.append('actor=?');args.append(int(actor))
  browser=q.get('browser',[''])[0]
  if browser:
   if browser!='none' and (len(browser)!=64 or any(ch not in '0123456789abcdef' for ch in browser)):raise ValueError('请选择有效访问记录')
   where.append('browser=?');args.append('' if browser=='none' else browser)
  detail=q.get('detail')==['1']
  if detail and options['ip']:
   ip=normalize_ip(options['ip']);where.append('ip=?');args.append(ip)
  if detail and not actor:
   if not options['ip']:raise ValueError('请选择要查看的IP或客户')
   role=q.get('role',[''])[0]
   if role:
    if role not in ['unknown','guest','admin','customer']:raise ValueError('请选择有效身份')
    where.append('role=?');args.append(role)
  clause=' WHERE '+' AND '.join(where)
  group="CASE WHEN actor>0 THEN 'account:'||actor ELSE 'ip:'||ip END" if view=='customer' else "ip||':'||actor||':'||role||':'||browser"
  ips,visits=c.execute(base_sql+'SELECT count(DISTINCT ip),count(DISTINCT id) FROM numbered'+clause,args).fetchone()
  total=c.execute(base_sql+'SELECT count(*) FROM (SELECT 1 FROM numbered'+clause+' GROUP BY '+group+')',args).fetchone()[0]
  if detail:total=c.execute(base_sql+'SELECT count(*) FROM numbered'+clause,args).fetchone()[0]
  pages=max(1,(total+options['pageSize']-1)//options['pageSize']);page=min(options['page'],pages)
  data.update(total=total,pages=pages,page=page,summary={'ips':ips,'visits':visits})
  tail=[*args,options['pageSize'],(page-1)*options['pageSize']]
  event_visit=q.get('eventVisit',[''])[0]
  if event_visit:
   if not event_visit.isdigit():raise ValueError('请选择有效访问')
   chosen=c.execute(base_sql+'SELECT * FROM numbered'+clause+' AND id=?',[*args,int(event_visit)]).fetchone()
   if not chosen:raise ValueError('未找到该访问记录')
   event_where=' WHERE ip=? AND actor=? AND role=? AND stamp BETWEEN ? AND ?'
   event_args=[chosen['ip'],chosen['actor'],chosen['role'],chosen['started'],chosen['last_seen']]
   if chosen['role']=='guest':event_where+=' AND browser=?';event_args.append(chosen['browser'])
   total=c.execute('SELECT count(*) FROM page_events'+event_where,event_args).fetchone()[0]
   pages=max(1,(total+options['pageSize']-1)//options['pageSize']);page=min(options['page'],pages)
   fields={r[1] for r in c.execute('PRAGMA table_info(page_events)')}
   detail_field='details' if 'details' in fields else "'{}' AS details"
   events=[dict(r) for r in c.execute('SELECT id,stamp,page,'+detail_field+' FROM page_events'+event_where+' ORDER BY stamp,id LIMIT ? OFFSET ?',[*event_args,options['pageSize'],(page-1)*options['pageSize']])]
   for index,event in enumerate(events,(page-1)*options['pageSize']+1):
    product=product_details(event.pop('details'))
    event.update(sequence=index,product=({'code':product['code'],'name':product.get('nameZh') or product.get('nameEn') or product['code'],'image':'/api/admin/visits/event-image?id='+str(event['id']) if product.get('photo') else None} if product else None))
   data.update(total=total,pages=pages,page=page,events=events)
   return data
  if detail:
   rows=[dict(r) for r in c.execute(base_sql+'SELECT id,ip,actor,role,label,browser,ordinal,started firstSeen,last_seen lastSeen,country,reason FROM numbered'+clause+' ORDER BY started DESC,id DESC LIMIT ? OFFSET ?',tail)]
   data['visits']=rows
  else:
   visitors=[dict(r) for r in c.execute(base_sql+'SELECT '+group+" recordKey,group_concat(DISTINCT ip) ip,actor,role,label,browser,max(ordinal) lifetimeOrdinal,min(started) firstSeen,max(last_seen) lastSeen,count(*) visitCount,group_concat(DISTINCT country) country,group_concat(DISTINCT reason) reason FROM numbered"+clause+' GROUP BY '+group+' ORDER BY lastSeen DESC,recordKey LIMIT ? OFFSET ?',tail)]
   attach_viewed_summary(c,visitors,view)
   data['visitors']=visitors
  return data


def attach_viewed_summary(c,visitors,view):
 """Attach per-row viewed product chips and page hints using indexed page_events lookups."""
 if not visitors:return
 fields={r[1] for r in c.execute('PRAGMA table_info(page_events)')}
 detail_field='details' if 'details' in fields else "'{}' AS details"
 for row in visitors:
  ip_list=[ip for ip in (row.get('ip') or '').split(',') if ip]
  if not ip_list or row.get('role')=='unknown':
   row.update(viewedProducts=[],viewedProductCount=0,viewedPages=[])
   continue
  placeholders=','.join('?'*len(ip_list))
  cond=f'ip IN ({placeholders}) AND actor=? AND role=? AND stamp BETWEEN ? AND ?'
  qargs=[*ip_list,row['actor'],row['role'],row['firstSeen'],row['lastSeen']]
  if view!='customer' and row.get('role')=='guest':
   cond+=' AND browser=?';qargs.append(row.get('browser') or '')
  events=c.execute(f'SELECT id,page,{detail_field} FROM page_events WHERE {cond} ORDER BY stamp DESC,id DESC LIMIT 120',qargs).fetchall()
  seen_codes=set();products=[];pages=[];seen_pages=set()
  for ev in events:
   pg=ev['page'] or ''
   if pg and pg not in seen_pages:
    seen_pages.add(pg);pages.append(pg)
   product=product_details(ev['details'])
   if product and product['code'] not in seen_codes:
    seen_codes.add(product['code'])
    if len(products)<3:
     products.append({
      'code':product['code'],
      'name':product.get('nameZh') or product.get('nameEn') or product['code'],
      'image':'/api/admin/visits/event-image?id='+str(ev['id']) if product.get('photo') else None,
     })
  row.update(viewedProducts=products,viewedProductCount=len(seen_codes),viewedPages=pages[:4])


def product_details(value):
 try:product=json.loads(value)
 except (TypeError,ValueError):return None
 return product if isinstance(product,dict) and isinstance(product.get('code'),str) and product['code'] else None

def event_image(path,event_id,images):
 if not isinstance(event_id,str) or not event_id.isdigit() or not 1<=int(event_id)<=10**15:raise ValueError('请选择有效浏览记录')
 if not Path(path).is_file():return None
 with readonly(path) as c:
  if 'details' not in {r[1] for r in c.execute('PRAGMA table_info(page_events)')}:return None
  row=c.execute('SELECT details FROM page_events WHERE id=?',(int(event_id),)).fetchone()
 product=product_details(row['details']) if row else None
 filename=product.get('photo') if product else None
 if not isinstance(filename,str) or not filename or Path(filename).name!=filename:return None
 image=(Path(images)/filename).resolve()
 return image if image.parent==Path(images).resolve() and image.is_file() else None
