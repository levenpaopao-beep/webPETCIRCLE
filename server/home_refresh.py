"""定期读取已发布工作台资料；仅在官网私有目录保存独立推荐指标。"""
import json,os,subprocess,threading,sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from server.home_recommendations import read_workbench

_LOCK=threading.Lock()
STATUS={'running':False,'sourceDate':'','checkedAt':'','error':''}

def load_snapshot(state):
 try:
  with sqlite3.connect('file:'+str(Path(state)/'website.sqlite')+'?mode=ro',uri=True) as c:
   row=c.execute("SELECT value FROM metadata WHERE key IN ('weekly_rank30','weekly_home_outbound') ORDER BY key='weekly_rank30' DESC LIMIT 1").fetchone()
   if row:return json.loads(row[0])
 except (sqlite3.Error,OSError,ValueError):pass
 try:return json.loads((Path(state)/'home-outbound.json').read_text())
 except (OSError,ValueError):return {}

def refresh(state,source):
 if not _LOCK.acquire(blocking=False):return
 STATUS.update(running=True)
 try:
  if os.environ.get('PETCIRCLE_SYNC_LOCAL')=='1':data=read_workbench(source)
  else:
   script=Path(__file__).with_name('home_recommendations.py').read_text()
   result=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','petcircle-formal','python3.11 - /opt/petcircle/current'],input=script,text=True,capture_output=True,timeout=120,check=True)
   data=json.loads(result.stdout)
  today=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
  if data.get('metric')!='近30天实际发货量' or data.get('sourceDate')!=today:raise ValueError('出库资料尚未更新，保留上次推荐')
  state=Path(state);old=load_snapshot(state)
  if old.get('sourceHash')!=data['sourceHash']:
   data['updatedAt']=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat();temp=state/('home-outbound-'+str(os.getpid())+'.tmp');temp.write_text(json.dumps(data,ensure_ascii=False));os.chmod(temp,0o600);os.replace(temp,state/'home-outbound.json')
  STATUS.update(sourceDate=data['sourceDate'],error='')
 except Exception:STATUS['error']='出库资料暂未更新，已保留上次有效数据'
 finally:
  STATUS.update(running=False,checkedAt=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat());_LOCK.release()

def start(state,source):
 def loop():
  while True:
   refresh(state,source)
   threading.Event().wait(900)
 thread=threading.Thread(target=loop,name='website-home-recommendations',daemon=True);thread.start();return thread
