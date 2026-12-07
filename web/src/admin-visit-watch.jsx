import React,{useEffect,useState} from 'react';
import {api} from './lib';
import {Help,Modal} from './ui';

const time=value=>new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(new Date(value*1000));
export function useVisitWatch(enabled){
 const [data,setData]=useState(null),[error,setError]=useState(''),[revision,setRevision]=useState(0),[open,setOpen]=useState(false);
 useEffect(()=>{if(!enabled){setData(null);setOpen(false);return}let active=true;const load=()=>api('/admin/visits/followups').then(d=>{if(active){setData(d);setError('')}}).catch(()=>{if(active)setError('回访提醒暂不可读取，请稍后重试。')});load();const timer=setInterval(()=>{if(document.visibilityState!=='hidden')load()},30000);const focus=()=>load();window.addEventListener('focus',focus);return()=>{active=false;clearInterval(timer);window.removeEventListener('focus',focus)}},[enabled,revision]);
 return {data,error,revision,open,setOpen,refresh:()=>setRevision(x=>x+1)};
}
export function VisitWatchAlerts({watch,onVisit}){
 const [page,setPage]=useState(1),[history,setHistory]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{if(!watch.open)return;let active=true;setBusy(true);setError('');api('/admin/visits/followups?page='+page).then(d=>{if(active)setHistory(d)}).catch(()=>{if(active)setError('回访提醒暂不可读取，请稍后重试。')}).finally(()=>{if(active)setBusy(false)});return()=>{active=false}},[watch.open,page,watch.revision]);
 const read=async id=>{setBusy(true);setError('');try{await api('/admin/visits/followups/read',{id});watch.refresh()}catch(e){setError(e.message)}finally{setBusy(false)}};
 return <>{watch.data?.unreadCount>0&&<div className="visit-watch-alert" role="status"><strong>{'重点访客再次访问'}</strong><span>{watch.data.unreadCount+'条未读回访提醒'}</span><button className="btn" onClick={()=>{setPage(1);watch.setOpen(true)}}>{'查看回访'}</button></div>}{watch.open&&<Modal title={'回访提醒'} close={()=>watch.setOpen(false)}><h2>{'回访提醒 '}<Help text="关注生效后，超过30分钟无活动再形成一次新访问时提醒；每分钟汇总，后台每30秒检查，连续浏览不重复。未读状态由后台管理员共用。IP可能变化或多人共用，不能单凭IP确认客户身份。"/></h2>{error&&<p className="form-error" role="alert">{error}</p>}{busy&&<p role="status">{'正在读取回访提醒…'}</p>}{history?.notices.map(n=><section className="visit-watch-notice" key={n.id}><h3>{n.label}</h3><p className="visit-ip">{n.ip}</p><p>{'回访时间：'+time(n.visitedAt)}</p><span>{n.readAt?'已读':'未读'}</span><div className="visit-watch-actions"><button className="btn secondary" disabled={busy} onClick={()=>{watch.setOpen(false);onVisit(n.ip)}}>{'查看浏览记录'}</button>{!n.readAt&&<button className="btn" disabled={busy} onClick={()=>read(n.id)}>{'标为已读'}</button>}</div></section>)}{history?.total===0&&!busy&&<p>{'暂无回访提醒。'}</p>}{history&&history.total>0&&<div className="pagination"><button disabled={busy||history.page<=1} onClick={()=>setPage(history.page-1)}>{'上一页'}</button><span>{history.page+' / '+history.pages}</span><button disabled={busy||history.page>=history.pages} onClick={()=>setPage(history.page+1)}>{'下一页'}</button></div>}</Modal>}</>;
}
export function VisitWatchEditor({ip,current,watch,close}){
 const [label,setLabel]=useState(current?.label||''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const save=async enabled=>{setBusy(true);setError('');try{await api('/admin/visits/followups',{ip,label:enabled?label:(current?.label||label),enabled});watch.refresh();close()}catch(e){setError(e.message)}finally{setBusy(false)}};
 return <Modal title={'重点关注'} close={close}><h2>{'重点关注'}</h2><p className="visit-ip">{ip}</p><form onSubmit={e=>{e.preventDefault();save(true)}}><label className="field">{'访客备注'}<input required maxLength={80} value={label} onChange={e=>setLabel(e.target.value)}/></label><div className="visit-watch-actions"><button className="btn" disabled={busy}>{'保存'}</button>{current?.enabled===1&&<button type="button" className="btn secondary" disabled={busy} onClick={()=>save(false)}>{'取消关注'}</button>}<Help text="仅关注这个IP，不能确认真实身份。保存后新形成的访问会在后台提醒，旧记录不提醒；取消关注不删除历史记录。未登录且更换IP可能无法识别。"/></div></form>{error&&<p className="form-error" role="alert">{error}</p>}</Modal>;
}
