import React,{useState} from 'react';
import {api} from './lib';
import {Field,Help} from './ui';

export function AdminMfaFlow({initial,onSuccess}){
 const [stage,setStage]=useState(initial),[code,setCode]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[completed,setCompleted]=useState(null),[saved,setSaved]=useState(false);
 const setup=async()=>{setBusy(true);setError('');try{setStage({...stage,...await api('/auth/mfa/setup',{})})}catch(e){setError(e.message)}finally{setBusy(false)}};
 const submit=async e=>{e.preventDefault();if(busy)return;setBusy(true);setError('');try{const d=await api('/auth/mfa/verify',{code});setCode('');if(d.recoveryCodes)setCompleted(d);else onSuccess(d.user)}catch(e){setError(e.message);setCode('')}finally{setBusy(false)}};
 const download=()=>{const blob=new Blob(['PETCIRCLE 管理员一次性恢复码\n请离线妥善保管，每个恢复码只能使用一次。\n\n'+completed.recoveryCodes.join('\n')],{type:'text/plain;charset=utf-8'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='PETCIRCLE-管理员恢复码.txt';a.click();URL.revokeObjectURL(url)};
 if(completed)return <div className="form-stack"><h3>{'保存恢复码'}</h3><p>{'手机丢失时，可用恢复码代替动态码。每个只能使用一次，关闭后无法再次查看。'}</p><ul className="mfa-recovery">{completed.recoveryCodes.map(x=><li key={x}>{x}</li>)}</ul><button className="btn secondary" onClick={download}>{'下载恢复码'}</button><label><input type="checkbox" checked={saved} onChange={e=>setSaved(e.target.checked)}/>{' 我已安全保存恢复码'}</label><button className="btn" disabled={!saved} onClick={()=>onSuccess(completed.user)}>{'进入管理后台'}</button></div>;
 return <div className="form-stack"><h3>{stage.mfaMode==='setup'?'绑定手机验证器':'管理员二次验证'}</h3>
  {stage.mfaMode==='setup'&&!stage.qr?<button className="btn" disabled={busy} onClick={setup}>{'显示绑定二维码'}</button>:<>
   {stage.qr&&<><p>{'用手机验证器添加账户并扫描二维码。'}</p><img className="mfa-qr" src={stage.qr} alt="管理员验证器绑定二维码"/><details><summary>{'无法扫码？手动输入绑定密钥'}</summary><p className="mfa-secret">{stage.secret}</p></details></>}
   <form className="form-stack" onSubmit={submit}><Field label={stage.mfaMode==='setup'?'验证器中的6位动态码':'动态码或恢复码'} name="mfaCode" value={code} onChange={e=>setCode(e.target.value)} autoComplete="one-time-code" inputMode={stage.mfaMode==='setup'?'numeric':'text'} required maxLength={32}/><button className="btn full" disabled={busy}>{busy?'正在验证…':stage.mfaMode==='setup'?'确认绑定':'验证并登录'}</button></form>
  </>}{error&&<p className="form-error" role="alert">{error}</p>}
 </div>
}

export function AdminSecurity({notify}){
 const [pending,setPending]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 if(pending)return <AdminMfaFlow initial={pending} onSuccess={()=>{setPending(null);notify('验证器已更换，请使用新验证器登录')}}/>;
 const change=async e=>{e.preventDefault();if(busy)return;const form=e.currentTarget,body=Object.fromEntries(new FormData(form));setBusy(true);setError('');try{setPending(await api('/auth/mfa/change',body));form.reset()}catch(e){setError(e.message)}finally{setBusy(false)}};
 return <section className="account-panel"><h2>{'账户安全'}</h2><p>{'手机验证器：已启用'}</p><h3>{'更换验证器 '}<Help text="更换成功后，旧验证器、旧恢复码及其他登录会话将立即失效。手机丢失时，可使用尚未使用的恢复码。"/></h3><form className="form-stack" onSubmit={change}><Field label="当前密码" name="password" type="password" autoComplete="current-password" required maxLength={128}/><Field label="当前动态码或恢复码" name="code" autoComplete="one-time-code" required maxLength={32}/><button className="btn" disabled={busy}>{busy?'正在核验…':'核验并更换验证器'}</button>{error&&<p className="form-error" role="alert">{error}</p>}</form></section>
}
