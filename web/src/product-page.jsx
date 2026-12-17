import React,{useEffect,useState} from 'react';
import {ArrowLeft,Envelope,WhatsappLogo} from '@phosphor-icons/react';
import {whatsappHref,emailHref,directContactAttrs} from './direct-contact';
import {categoryById} from './category-seo';
import {QuickSelect} from './customer';
import {languageInfo,localized} from './i18n';
import {api,money,pname} from './lib';
import {ContactBand} from './pages';
import {routeHref} from './public-routes';
import {MinimumRule} from './quotation-rules';

function priceRangeText(p,t){
 const prices=(p?.variants||[]).map(v=>v.price).filter(v=>typeof v==='number'&&Number.isFinite(v));
 if(!prices.length)return t('Contact for pricing');
 const min=Math.min(...prices),max=Math.max(...prices);
 return money(min,p.currency)+(max>min?' – '+money(max,p.currency):'');
}

export function ProductPage({code,initialProduct=null,initialRelatedProducts=[],categories=[],t,lang,user,add,notify,quotationRules}){
 const [product,setProduct]=useState(()=>initialProduct?.code===code?initialProduct:null);
 const [related,setRelated]=useState(()=>initialProduct?.code===code?initialRelatedProducts:[]);
 const [selected,setSelected]=useState(0);
 const [busy,setBusy]=useState(()=>!(initialProduct?.code===code));
 const [failed,setFailed]=useState(false);

 useEffect(()=>{
  let active=true;
  setSelected(0);
  setFailed(false);
  if(initialProduct?.code===code&&!user?.id&&!user?.currency&&!user?.isVip){
   setProduct(initialProduct);
   setRelated(initialRelatedProducts||[]);
   setBusy(false);
   return;
  }
  setBusy(true);
  api('/products/'+encodeURIComponent(code)).then(d=>{
   if(!active)return;
   setProduct(d.product);
   const catId=(d.product?.categoryIds||[]).find(id=>categoryById(id));
   if(catId&&(!initialRelatedProducts||!initialRelatedProducts.length)){
    api('/products?'+new URLSearchParams({category:catId,page:1,sort:'popular'})).then(list=>{
     if(active)setRelated((list.products||[]).filter(item=>item.code!==code).slice(0,4));
    }).catch(()=>{});
   }
  }).catch(()=>{if(active)setFailed(true)}).finally(()=>{if(active)setBusy(false)});
  return()=>{active=false};
 },[code,user?.currency,user?.id,user?.isVip]);

 if(busy&&!product)return <div className="page-shell"><div className="loading" role="status">{t('Loading product…')}</div></div>;
 if(failed||!product)return <div className="page-shell empty"><h1>{t('Product unavailable')}</h1><a className="btn" href={routeHref('collection')}><ArrowLeft size={18}/>{t('Back to collection')}</a></div>;

 const images=product.images?.length?product.images:[product.image].filter(Boolean);
 const guide=(lang==='zh'?product.guideZh:product.guideEn)||('/media/guides/size-guide-'+languageInfo(lang).guide+'.jpeg');
 const primaryCatId=(product.categoryIds||[]).find(id=>categoryById(id));
 const primaryCat=primaryCatId?categoryById(primaryCatId):null;
 const liveCat=primaryCatId?categories.find(c=>c.id===primaryCatId):null;
 const primaryCatLabel=liveCat?localized(liveCat.translations||{zh:liveCat.zh,en:liveCat.en},lang):primaryCat?(lang==='zh'?primaryCat.zh:primaryCat.en):null;
 const rules=product.quotationRules||quotationRules;
 const hasSalesBadge=Number.isSafeInteger(product.soldCount)&&product.soldCount>=0&&(product.soldCount===0||product.soldCount>10000);

 return <>
  <div className="page-shell product-landing">
   <nav className="page-breadcrumb" aria-label={t('Breadcrumb')}>
    <a href={routeHref('home')}>{t('Home')}</a>
    <span aria-hidden="true">/</span>
    <a href={routeHref('collection')}>{t('Collection')}</a>
    {primaryCat&&<>
     <span aria-hidden="true">/</span>
     <a href={`/collection/${primaryCat.slug}`}>{primaryCatLabel}</a>
    </>}
    <span aria-hidden="true">/</span>
    <span aria-current="page">{pname(product,lang)}</span>
   </nav>

   <div className="product-detail">
    <div className="detail-image">
     <div className="product-photo product-landing-photo">
      {images[selected]?<img src={images[selected]} alt={pname(product,lang)}/>:<div className="photo-unavailable">{t('Photo pending')}</div>}
      <span className="product-wordmark" aria-label={"PETCIRCLE®"}>PETCIRCLE<sup aria-hidden="true">®</sup></span>
      {hasSalesBadge&&<img className="product-sales-badge" src={product.soldCount===0?'/brand/product-new-approved-v1.png':'/brand/product-hot-approved-v1.png'} alt={product.soldCount===0?'NEW':'HOT'}/>}
     </div>
     {images.length>1&&<div className="product-thumbnails">{images.map((src,i)=><button key={src} aria-label={t(`产品图片 ${i+1}`,`Product image ${i+1}`)} aria-pressed={selected===i} onClick={()=>setSelected(i)}><img src={src} alt={pname(product,lang)}/></button>)}</div>}
    </div>

    <div>
     <div className="product-code-sales">
      <span className="eyebrow">{product.code}</span>
      {Number.isSafeInteger(product.soldCount)&&product.soldCount>=0&&<small>{t('Sold count').replace('{count}',product.soldCount.toLocaleString(lang==='zh'?'zh-CN':'en-US'))}</small>}
     </div>
     <h1>{pname(product,lang)}</h1>
     <p className="product-landing-price"><span className="wholesale-price">{priceRangeText(product,t)}</span></p>
     <p className="subtle"><MinimumRule rules={rules} currency={product.currency} t={t}/></p>
     {localized({zh:product.descriptionZh,en:product.descriptionEn},lang)&&<p className="product-description">{localized({zh:product.descriptionZh,en:product.descriptionEn},lang)}</p>}
     <details className="size-guide">
      <summary>{t('Size guide')}</summary>
      <p>{t('For regular styles only. Confirm the size chart for your selected style.')}</p>
      <a href={guide} target="_blank" rel="noreferrer"><img src={guide} alt={t('General size guide')}/></a>
     </details>
     <QuickSelect p={{...product,quotationRules:rules}} t={t} lang={lang} add={add} notify={notify}/>
     <div className="detail-direct-contact">
      <span className="detail-direct-label">{t('Ask about this style')}</span>
      <div className="detail-direct-actions">
       <a className="detail-direct-btn is-whatsapp" href={whatsappHref({lang,product})} target="_blank" rel="noopener noreferrer" {...directContactAttrs('whatsapp',product,lang)}><WhatsappLogo size={17}/><span>{t('WhatsApp this style')}</span></a>
       <a className="detail-direct-btn is-email" href={emailHref({lang,product})} {...directContactAttrs('email',product,lang)}><Envelope size={17}/><span>{t('Email this style')}</span></a>
      </div>
     </div>
     <a className="detail-contact" href="#/contact">{t('Need help? Contact us')}</a>
    </div>
   </div>

   {related.length>0&&<section className="section product-related" aria-labelledby="related-styles-title">
    <div className="section-heading">
     <h2 id="related-styles-title">{t('Related styles')}</h2>
     <a href={primaryCat?`/collection/${primaryCat.slug}`:routeHref('collection')}>{t('View Collection')}</a>
    </div>
    <div className="product-grid product-related-grid">
     {related.map(item=>{const waLabel=t('WhatsApp inquiry for {code}').replace('{code}',item.code),mailLabel=t('Email inquiry for {code}').replace('{code}',item.code);return <article className="product-card" key={item.code}>
      <div className="product-photo-wrap">
       <a className="product-photo" href={`/product/${encodeURIComponent(item.code)}`} aria-label={pname(item,lang)}>
        {item.image?<img src={item.image} alt={pname(item,lang)} loading="lazy"/>:<div className="photo-unavailable">{t('Photo pending')}</div>}
        <span className="product-wordmark" aria-label={"PETCIRCLE®"}>PETCIRCLE<sup aria-hidden="true">®</sup></span>
       </a>
       <div className="product-card-concierge">
        <a className="product-concierge-btn is-whatsapp" href={whatsappHref({lang,product:item})} target="_blank" rel="noopener noreferrer" aria-label={waLabel} title={waLabel} {...directContactAttrs('whatsapp',item,lang)}><WhatsappLogo size={16}/></a>
        <a className="product-concierge-btn is-email" href={emailHref({lang,product:item})} aria-label={mailLabel} title={mailLabel} {...directContactAttrs('email',item,lang)}><Envelope size={16}/></a>
       </div>
      </div>
      <div className="product-caption">
       <small>{item.code}</small>
       <h3><a href={`/product/${encodeURIComponent(item.code)}`}>{pname(item,lang)}</a></h3>
       <div className="product-bottom"><span className="wholesale-price">{priceRangeText(item,t)}</span></div>
      </div>
     </article>})}
    </div>
   </section>}
  </div>
  <ContactBand t={t}/>
 </>;
}
