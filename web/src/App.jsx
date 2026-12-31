import {Topic,track} from './topics';
import {BrandMark} from './brand';
import React,{useEffect,useState} from 'react';
import {ArrowRight,Bag,User,Globe,List,X,WhatsappLogo} from '@phosphor-icons/react';
import {whatsappHref,emailHref,directContactAttrs,isMobileDevice} from './direct-contact';
import {api,stored,englishError} from './lib';
import {company} from './content';
import {Home,Collection,About,OEM,Contact} from './pages';
import {GuidePage} from './guides';
import {ProductPage} from './product-page';
import {Auth,ProductModal,QuoteBag,Account} from './customer';
import {Admin} from './admin';
import {ContactModal,DirectContactModal} from './contact';
import {normalizeLanguage,languageInfo,enabledLanguages,translator} from './i18n';
import {topicSlugs,isPublicPath,pageMetaFor,publicOrigin,routeFor,routeHref} from './public-routes';

export function App({topicIndex,initialPublicRoute,initialCategories,initialSections,initialProducts,initialProduct=null,initialRelatedProducts=[]}={}){const [lang,setLang]=useState(()=>normalizeLanguage(stored('petcircle-language','en'))),[route,setRoute]=useState(()=>initialPublicRoute||routeFor()),[user,setUser]=useState(null),[ready,setReady]=useState(false),[contactOpen,setContactOpen]=useState(false),[directModal,setDirectModal]=useState(null),[auth,setAuth]=useState(null),[product,setProduct]=useState(null),[toast,setToast]=useState(''),[mobile,setMobile]=useState(false),[quotationRules,setQuotationRules]=useState(null),[categories,setCategories]=useState(()=>initialCategories||[]),[cart,setCart]=useState(stored('petcircle-cart',[])),[cartProducts,setCartProducts]=useState({});const page=route.split('?')[0],uiLang=page==='admin'?'zh':lang,t=translator(uiLang),notify=e=>{const s=typeof e==='string'?e:e.message;setToast(uiLang==='en'&&/[\u3400-\u9fff]/.test(s)?englishError(s):s)},go=next=>{
 const href=routeHref(next);
 if(href!==location.pathname+location.search+location.hash)history.pushState(null,'',href);
 showRoute();
 };
 function showRoute(){
  setRoute(routeFor());
  setMobile(false);
  setProduct(null);
  window.scrollTo({top:0,behavior:'instant'});
 }
 useEffect(()=>{if(!ready)return;if(page.startsWith('product/')){api('/visits/page',{page:'product',productCode:page.slice('product/'.length)}).catch(()=>{});return}api('/visits/page',{page:['','home','products','collection','contact','about','oem','quote','cart','account','admin'].includes(page)?page:page.startsWith('topic/')?'topic':page.startsWith('guide/')?'about':'notfound'}).catch(()=>{})},[route,ready,user?.id]);
 useEffect(()=>{if(ready&&product)api('/visits/page',{page:'product',productCode:product.code}).catch(()=>{})},[product,ready]);
 useEffect(()=>{if(ready&&contactOpen)api('/visits/page',{page:'contact'}).catch(()=>{})},[contactOpen,ready]);
 useEffect(()=>{window.addEventListener('hashchange',showRoute);window.addEventListener('popstate',showRoute);api('/me').then(d=>setUser(d.user)).catch(notify).finally(()=>setReady(true));const refreshCategories=()=>api('/categories').then(d=>setCategories(d.categories)).catch(notify);api('/quotation-rules').then(d=>setQuotationRules(d.rules)).catch(notify);window.addEventListener('petcircle-categories-updated',refreshCategories);return()=>{window.removeEventListener('hashchange',showRoute);window.removeEventListener('popstate',showRoute);window.removeEventListener('petcircle-categories-updated',refreshCategories)}},[]);
 useEffect(()=>{let active=true;setProduct(null);setCategories([]);api('/categories').then(d=>{if(active)setCategories(d.categories)}).catch(notify);return()=>{active=false}},[user?.id,user?.role,user?.isVip]);
 useEffect(()=>{localStorage.setItem('petcircle-language',JSON.stringify(lang));document.documentElement.lang=languageInfo(uiLang).tag;document.documentElement.dir=languageInfo(uiLang).direction;if(page.startsWith('topic/'))return;const activePage=pageMetaFor(route,route===initialPublicRoute?initialProduct:null);const isPublic=page!=='admin'&&isPublicPath(activePage.path);
 const activeTitle=isPublic&&uiLang==='en'?activePage.title:t("PETCIRCLE | Pet apparel, thoughtfully made");
 const activeUrl=publicOrigin+(isPublic?activePage.path:'/');
 document.title=activeTitle;
 const canonical=document.querySelector('link[rel="canonical"]');
 const description=document.querySelector('meta[name="description"]');
 const ogTitle=document.querySelector('meta[property="og:title"]');
 const ogDescription=document.querySelector('meta[property="og:description"]');
 const ogUrl=document.querySelector('meta[property="og:url"]');
 if(canonical)canonical.href=activeUrl;
 if(description)description.content=activePage.description;
 if(ogTitle)ogTitle.content=activeTitle;
 if(ogDescription)ogDescription.content=activePage.description;
 if(ogUrl)ogUrl.content=activeUrl;},[lang,page,route]);
 useEffect(()=>{localStorage.setItem('petcircle-cart',JSON.stringify(cart));const codes=[...new Set(cart.map(x=>x.code))];Promise.all(codes.map(code=>api('/products/'+encodeURIComponent(code)).then(d=>[code,d.product]).catch(()=>[code,null]))).then(rows=>setCartProducts(Object.fromEntries(rows)))},[cart,user?.currency,user?.id,user?.isVip]);
 useEffect(()=>{if(!toast)return;const id=setTimeout(()=>setToast(''),6500);return()=>clearTimeout(id)},[toast]);useEffect(()=>{const f=()=>api('/me').then(d=>setUser(d.user)).catch(()=>{});window.addEventListener('focus',f);return()=>window.removeEventListener('focus',f)},[]);
 const add=(p,lines)=>{const topic=page.startsWith('topic/')?page.split('/')[1]:undefined;setCart(old=>{const copy=[...old];lines.forEach(l=>{const i=copy.findIndex(x=>x.sku===l.sku);if(i>=0)copy[i]={...copy[i],topics:[...new Set([...(copy[i].topics||[]),copy[i].topic,topic].filter(Boolean))],topic:topic||copy[i].topic,quantity:copy[i].quantity+l.quantity};else copy.push({...l,topic,code:p.code})});return copy});setProduct(null);notify(t("Added to your quote bag"))};const logout=async()=>{await api('/logout',{});setUser(null);setCart([]);go('home')};const props={topicIndex,lang:uiLang,t,user,notify,go,setProduct,categories,quotationRules,ready,setAuth,add};
 const handleLink=e=>{
  const link=e.target.closest('a');
  const directKind=link?.getAttribute('data-direct-contact');
  if(directKind==='whatsapp'&&page.startsWith('topic/'))track(page.split('/')[1],'whatsapp');
  if(directKind&&page!=='admin'){
   api('/visits/page',{page:directKind==='whatsapp'?'contact_whatsapp':'contact_inquiry'}).catch(()=>{});
   if(directKind==='email'||(directKind==='whatsapp'&&!isMobileDevice())){
    e.preventDefault();e.stopPropagation();
    const code=link.getAttribute('data-product-code')||'';
    const displayName=link.getAttribute('data-product-name')||'';
    const customText=link.getAttribute('data-quote-text')||'';
    const customSource=link.getAttribute('data-quote-source')||'';
    setMobile(false);setContactOpen(false);setAuth(null);
    setDirectModal({mode:directKind,product:code?{code,displayName}:null,customText,customSource});
    return;
   }
  }
  const href=link?.getAttribute('href');
  if(href?.startsWith('/collection/')&&(page.startsWith('topic/')||topicSlugs.includes(href.split('/')[2])))return;
  if(page.startsWith('topic/')&&href?.startsWith('/'))return;
  if(href==='#/contact'&&page!=='admin'){
   e.preventDefault();e.stopPropagation();setMobile(false);setProduct(null);setAuth(null);setContactOpen(true);
   return;
  }
  if(!href?.startsWith('/')||href.startsWith('//')||link.target||link.hasAttribute('download')||
     e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey||e.defaultPrevented)return;
  const url=new URL(href,location.origin);
  if(!isPublicPath(url.pathname))return;
  e.preventDefault();
  go(routeFor(url));
 };
 return <div style={{display:'contents'}} onClickCapture={handleLink}><header className="site-header"><BrandMark t={t}/><nav className={mobile?'open':''} aria-label={t("Main navigation")}>{[['home','首页','Home'],['collection','现货产品','Collection'],['about','关于我们','About'],['oem','贴牌定制','OEM / ODM'],['contact','联系我们','Contact']].map(([p,z,e])=><a key={p} className={(page===p||p==='collection'&&page.startsWith('topic/'))?'active':''} href={p==='contact'?'#/contact':routeHref(p)}>{t(z,e)}</a>)}</nav><div className="header-actions">{page!=='admin'&&<label className="language"><Globe size={17}/><select aria-label={t('选择语言','Choose language')} value={lang} onChange={e=>setLang(normalizeLanguage(e.target.value))}>{enabledLanguages.map(l=><option key={l.code} value={l.code}>{l.label}</option>)}</select></label>}{page!=='admin'&&<a className="header-whatsapp-link" href={whatsappHref({lang:uiLang})} target="_blank" rel="noopener noreferrer" aria-label={t("Chat on WhatsApp")} title={t("Chat on WhatsApp")} {...directContactAttrs('whatsapp',null,uiLang)}><WhatsappLogo size={18}/><span>WhatsApp</span></a>}<button className="account-link" aria-label={user?t("Account"):t("Sign in")} onClick={()=>user?go('account'):setAuth('login')}><User size={18}/><span>{user?t("Account"):t("Sign in")}</span></button><button className="bag-link" aria-label={t(`询价单 ${cart.length} 项`,`Quote list, ${cart.length} items`)} onClick={()=>go('quote')}><Bag size={21}/><span>{t("Quote")} ({cart.length})</span></button><button className="mobile-menu" aria-label={t("Open navigation")} onClick={()=>setMobile(!mobile)}>{mobile?<X size={24}/>:<List size={24}/>}</button></div></header><main>{page.startsWith('topic/')?<Topic key={route} {...props} route={route} initial={initialProducts?.slug?initialProducts:null}/>:page==='home'?<Home {...props} initialSections={initialSections}/>:page==='collection'?<Collection key={route} {...props} route={route} initialProducts={route===initialPublicRoute?initialProducts:null}/>:page.startsWith('guide/')?<GuidePage key={route} slug={page.slice('guide/'.length)} {...props}/>:page.startsWith('product/')?<ProductPage key={route} code={page.slice('product/'.length)} {...props} initialProduct={route===initialPublicRoute?initialProduct:null} initialRelatedProducts={route===initialPublicRoute?initialRelatedProducts:[]}/>:page==='about'?<About {...props}/>:page==='oem'?<OEM {...props}/>:page==='contact'?<Contact {...props}/>:page==='quote'?<QuoteBag {...props} cart={cart} setCart={setCart} products={cartProducts}/>:page==='account'?<Account {...props} setUser={setUser} logout={logout}/>:page==='admin'?<Admin {...props}/>:<div className="page-shell empty"><h1>{t("Page not found")}</h1><button className="btn" onClick={()=>go('home')}>{t("Back home")}</button></div>}</main><footer><div className="footer-top"><div><BrandMark t={t} footer/><p>{t("Thoughtful apparel for life together.")}</p></div><div><h3>{t("Explore")}</h3><a href={routeHref('collection')}>{t("In-stock collection")}</a><a href={routeHref('oem')}>{t("OEM / ODM")}</a><a href="/guides/private-label-oem-pet-apparel">{t("Wholesale guides")}</a><a href={routeHref('about')}>{t("About PETCIRCLE")}</a></div><div><h3>{t("Let’s talk")}</h3><a href={emailHref({lang:uiLang})} {...directContactAttrs('email',null,uiLang)}>levenwong@foxmail.com</a><a href={whatsappHref({lang:uiLang})} target="_blank" rel="noopener noreferrer" {...directContactAttrs('whatsapp',null,uiLang)}>WhatsApp +852 8483 1068</a><span>{t("WeChat")}: levenwong</span></div></div><div className="footer-bottom"><span>© 2026 PETCIRCLE · {t('昆山加元服装服饰有限公司',company)}</span><button onClick={()=>go('admin')}>{t("Administration")}</button></div></footer>{page!=='admin'&&<a className="floating-whatsapp" href={whatsappHref({lang:uiLang})} target="_blank" rel="noopener noreferrer" aria-label={t("Chat on WhatsApp")} title={t("Chat on WhatsApp")} {...directContactAttrs('whatsapp',null,uiLang)}><WhatsappLogo size={19}/><span>WhatsApp</span></a>}{toast&&<div className="toast" role="status"><span>{toast}</span><button aria-label={t("Close notification")} onClick={()=>setToast('')}><X size={18}/></button></div>}{contactOpen&&<ContactModal t={t} lang={uiLang} source={page} close={()=>setContactOpen(false)}/>} {auth&&<Auth lang={lang} mode={auth} setMode={setAuth} t={t} onSuccess={u=>{setUser(u);setAuth(null);notify(t("You are signed in"))}}/>}{product&&<ProductModal p={product} {...props} close={()=>setProduct(null)} add={add}/>}{directModal&&<DirectContactModal mode={directModal.mode} product={directModal.product} customText={directModal.customText} customSource={directModal.customSource} lang={uiLang} source={page} t={t} close={()=>setDirectModal(null)}/>}</div>
}
