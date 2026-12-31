import React,{useEffect,useState} from 'react';
import {ArrowSquareOut,Check,Copy,Envelope,Phone,WhatsappLogo,User} from '@phosphor-icons/react';
import {Modal,Field} from './ui';
import {api,englishError,date} from './lib';
import {CONTACT_EMAIL,WHATSAPP_DISPLAY,emailDraft,emailHref,gmailComposeHref,whatsappHref,whatsappMessage} from './direct-contact';
export const contactDetails=[['email','邮箱','Email','levenwong@foxmail.com',Envelope],['whatsapp','WhatsApp','WhatsApp','+852 8483 1068',WhatsappLogo],['wechat','微信','WeChat','levenwong',User],['phone','电话','Phone','+86 130 0324 6055',Phone]];
export function DirectContactModal({mode,product,customText='',customSource='',lang,source,t,close}){
 const [qrUrl,setQrUrl]=useState('');
 const [copied,setCopied]=useState(false);
 const [busy,setBusy]=useState(false);
 const [sent,setSent]=useState(false);
 const [error,setError]=useState('');
 const [key]=useState(()=>crypto.randomUUID());
 const waText=customText||whatsappMessage({lang,product});
 const waUrl=customText?`https://wa.me/${WHATSAPP_DISPLAY.replace(/\D/g,'')}?text=${encodeURIComponent(waText)}`:whatsappHref({lang,product});
 const baseDraft=emailDraft({lang,product});
 const draft=customText?{subject:baseDraft.subject,body:customText}:baseDraft;
 const mailtoUrl=emailHref({lang,product});
 const gmailUrl=gmailComposeHref({lang,product});

 useEffect(()=>{
  if(mode!=='whatsapp')return;
  let active=true;
  import('qrcode').then(mod=>{
   const qr=mod.default||mod;
   return qr.toDataURL(waUrl,{width:220,margin:1,color:{dark:'#102b3d',light:'#ffffff'}});
  }).then(url=>{if(active)setQrUrl(url)}).catch(()=>{});
  return()=>{active=false};
 },[mode,waUrl]);

 const copyValue=async value=>{
  try{await navigator.clipboard.writeText(value);setCopied(true);setTimeout(()=>setCopied(false),2000)}catch{setError(t("Select the number or email to copy it"))}
 };

 if(mode==='whatsapp'){
  return <Modal title={t("Chat on WhatsApp")} close={close}>
   <div className="direct-modal">
    <span className="eyebrow">WhatsApp</span>
    <h2>{WHATSAPP_DISPLAY}</h2>
    {product?.code&&<p className="direct-modal-style">{product.code}{product.displayName?' · '+product.displayName:''}</p>}
    <div className="direct-qr-box">
     {qrUrl?<img src={qrUrl} alt={t("WhatsApp QR code")} width={200} height={200}/>:<div className="direct-qr-loading" role="status">{t("Loading…")}</div>}
    </div>
    <p className="subtle direct-qr-hint">{t("Scan with your phone to chat on WhatsApp")}</p>
    <p className="direct-prefill-preview"><small>{t("Pre-filled message")}</small><span>{waText}</span></p>
    <div className="direct-modal-actions">
     <a className="btn full" href={waUrl} target="_blank" rel="noopener noreferrer"><WhatsappLogo size={18}/>{t("Open WhatsApp Web")}<ArrowSquareOut size={16}/></a>
     <button type="button" className="btn secondary full" onClick={()=>copyValue(WHATSAPP_DISPLAY)}>{copied?<Check size={17}/>:<Copy size={17}/>}{copied?t("Copied"):t("Copy WhatsApp number")}</button>
    </div>
    {error&&<p className="form-error" role="alert">{error}</p>}
   </div>
  </Modal>;
 }

 return <Modal title={t("Email PETCIRCLE")} close={close}>
  <div className="direct-modal direct-email-modal">
   <span className="eyebrow">{t("Email")}</span>
   <h2>{CONTACT_EMAIL}</h2>
   {product?.code&&<p className="direct-modal-style">{product.code}{product.displayName?' · '+product.displayName:''}</p>}
   <div className="direct-email-shortcuts">
    <button type="button" className="btn secondary small" onClick={()=>copyValue(CONTACT_EMAIL)}>{copied?<Check size={16}/>:<Copy size={16}/>}{copied?t("Copied"):t("Copy email address")}</button>
    <a className="btn secondary small" href={gmailUrl} target="_blank" rel="noopener noreferrer"><Envelope size={16}/>{t("Open in Gmail")}<ArrowSquareOut size={15}/></a>
    <a className="btn secondary small" href={mailtoUrl}><Envelope size={16}/>{t("Open mail app")}</a>
   </div>
   <div className="direct-email-divider"><span>{t("Or send a quick message here")}</span></div>
   {sent?<div className="message-success" role="status"><Check size={32}/><h3>{t("Message received")}</h3><p>{t("We’ll contact you using the details you provided.")}</p><button className="btn" onClick={close}>{t("Done")}</button></div>:<form className="form-stack" onSubmit={async e=>{e.preventDefault();if(busy)return;const fields=Object.fromEntries(new FormData(e.currentTarget));if(![fields.email,fields.phone,fields.wechat].some(v=>v.trim())){setError(t("Please provide at least one contact method"));return}setBusy(true);setError('');try{await api('/messages',{...fields,language:lang,source:customSource||(product?.code?`email:${product.code}`:`email:${source}`),requestKey:key});setSent(true)}catch(err){setError(t(err.message,englishError(err.message)))}finally{setBusy(false)}}}>
    <Field name="name" label={t("Name *")} autoComplete="name" required maxLength={100}/>
    <fieldset className="contact-fields"><legend>{t("Contact details (at least one)")}</legend><Field name="email" type="email" label={t("Email")} autoComplete="email" maxLength={254}/><Field name="phone" type="tel" label={t("Phone / WhatsApp")} autoComplete="tel" maxLength={100}/><Field name="wechat" label={t("WeChat")} maxLength={100}/></fieldset>
    <label className="field"><span>{t("Your message (optional)")}</span><textarea name="message" rows={3} maxLength={3000} defaultValue={draft.body}/></label>
    {error&&<p className="form-error" role="alert">{error}</p>}
    <button className="btn full" type="submit" disabled={busy}>{busy?t("Sending…"):t("Send message")}</button>
   </form>}
  </div>
 </Modal>;
}
export function ContactDetails({t}){const [copied,setCopied]=useState(''),[error,setError]=useState('');return <div className="contact-methods">{contactDetails.map(([id,z,e,value,Icon])=><button key={id} type="button" onClick={async()=>{try{await navigator.clipboard.writeText(value);setCopied(id);setError('')}catch{setError(t("Select the number or email to copy it"))}}} aria-label={t("Copy")+' '+t(z,e)}><Icon size={21}/><span><small>{t(z,e)}</small><strong>{value}</strong></span>{copied===id?<Check size={17}/>:<Copy size={17}/>}</button>)}{error&&<span role="status">{error}</span>}</div>}
export function ContactModal({t,lang,close,source}){const [busy,setBusy]=useState(false),[sent,setSent]=useState(false),[error,setError]=useState(''),[key]=useState(()=>crypto.randomUUID());return <Modal title={t("Contact us")} close={close} wide><div className="contact-modal"><header><span className="eyebrow">PETCIRCLE</span><h2>{t("Let’s discuss your project")}</h2></header><div className="contact-modal-grid"><section><h3>{t("Our contact details")}</h3><ContactDetails t={t}/></section><section>{sent?<div className="message-success" role="status"><Check size={32}/><h3>{t("Message received")}</h3><p>{t("We’ll contact you using the details you provided.")}</p><button className="btn" onClick={close}>{t("Done")}</button></div>:<form className="form-stack" onSubmit={async e=>{e.preventDefault();if(busy)return;const fields=Object.fromEntries(new FormData(e.currentTarget));if(![fields.email,fields.phone,fields.wechat].some(v=>v.trim())){setError(t("Please provide at least one contact method"));return}setBusy(true);setError('');try{await api('/messages',{...fields,language:lang,source,requestKey:key});setSent(true)}catch(err){setError(t(err.message,englishError(err.message)))}finally{setBusy(false)}}}><h3>{t("Leave your details. We’ll get in touch.")}</h3><Field name="name" label={t("Name *")} autoComplete="name" required maxLength={100}/><fieldset className="contact-fields"><legend>{t("Contact details (at least one)")}</legend><Field name="email" type="email" label={t("Email")} autoComplete="email" maxLength={254}/><Field name="phone" type="tel" label={t("Phone / WhatsApp")} autoComplete="tel" maxLength={100}/><Field name="wechat" label={t("WeChat")} maxLength={100}/></fieldset><Field name="company" label={t("Company (optional)")} autoComplete="organization" maxLength={200}/><label className="field"><span>{t("Your message (optional)")}</span><textarea name="message" rows={4} maxLength={3000}/></label>{error&&<p className="form-error" role="alert">{error}</p>}<button className="btn full" type="submit" disabled={busy}>{busy?t("Sending…"):t("Send message")}</button></form>}</section></div></div></Modal>}
export function AdminMessages({notify,onRead,revision}){const [messages,setMessages]=useState([]),[selected,setSelected]=useState(null),[page,setPage]=useState(1),[pages,setPages]=useState(1),[loading,setLoading]=useState(true);React.useEffect(()=>{let active=true;const refresh=()=>api('/admin/messages?page='+page).then(d=>{if(active){setMessages(d.messages);setPages(d.pages)}}).catch(notify).finally(()=>{if(active)setLoading(false)});refresh();const timer=setInterval(refresh,30000);return()=>{active=false;clearInterval(timer)}},[page,revision]);return selected?<section className="admin-message-detail"><button className="text-link" onClick={()=>setSelected(null)}>返回留言列表</button><h2>{selected.name}{selected.company?' · '+selected.company:''}</h2><dl>{[['邮箱',selected.email],['电话／WhatsApp',selected.phone],['微信',selected.wechat],['提交时间',date(selected.created_at)],['留言',selected.message||'未填写']].map(([k,v])=>v&&<div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></section>:<><div className="inquiry-list">{loading?<p>正在加载留言…</p>:messages.length?messages.map(m=><button key={m.id} className={m.unread?'unread':''} onClick={async()=>{try{await api('/admin/messages',{id:m.id});setSelected({...m,unread:0});setMessages(old=>old.map(x=>x.id===m.id?{...x,unread:0}:x));onRead()}catch(e){notify(e)}}}>{m.unread&&<span className="unread-tag">新留言 · 未读</span>}<div className="inquiry-content"><span><strong>{m.name}{m.company?' · '+m.company:''}</strong><small>{m.email||m.phone||m.wechat}</small></span><span>{date(m.created_at)}</span><span className="message-preview">{m.message.slice(0,100)||'查看联系方式'}</span></div></button>):<div className="empty">暂时没有客户留言</div>}</div><div className="pagination"><button disabled={page<=1} onClick={()=>setPage(page-1)}>上一页</button><span>{page} / {pages}</span><button disabled={page>=pages} onClick={()=>setPage(page+1)}>下一页</button></div></>}
