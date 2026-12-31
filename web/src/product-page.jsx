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
 if(p?.priceHidden)return t('注册/登录后查看价格','Sign in to view price');
 const prices=(p?.variants||[]).map(v=>v.price).filter(v=>typeof v==='number'&&Number.isFinite(v));
 if(!prices.length)return t('Contact for pricing');
 const min=Math.min(...prices),max=Math.max(...prices);
 return money(min,p.currency)+(max>min?' – '+money(max,p.currency):'');
}

function buildB2bSpecs(product,primaryCat,lang){
 const isZh=lang==='zh';
 const sizes=[...new Set((product?.variants||[]).map(v=>v.size).filter(Boolean))];
 const colors=[...new Set((product?.variants||[]).map(v=>isZh?(v.color||v.colorEn):(v.colorEn||v.color)).filter(Boolean))];
 const slug=primaryCat?.slug||'';
 const nameLower=(product?.nameEn||'').toLowerCase();
 let craftEn='Private-label neck labels, woven care tags, hangtags, and custom polybags; embroidery or screen printing on request.';
 let craftZh='支持品牌领标、洗水唛、吊牌及定制包装袋；按款式支持绣花或丝印加工。';
 if(slug.includes('blank')||slug.includes('hoodie')||nameLower.includes('blank')||nameLower.includes('diy')){
  craftEn='Blank base engineered for DTF, HTV heat transfer, screen printing, and multi-head embroidery; clean back panel with private-label tag swap.';
  craftZh='专为 DTF 烫画、HTV 热转印、丝印及多头刺绣设计的空白坯衣，后背平整留白，支持更换品牌领标。';
 }else if(slug.includes('knit')||slug.includes('fall-winter')||nameLower.includes('knit')||nameLower.includes('sweater')){
  craftEn='Computerized flat-knit construction with ribbed stretch cuffs; supports custom yarn colors, jacquard patterns, and woven brand labels.';
  craftZh='电脑横机针织工艺搭配弹性罗纹袖口；支持定制纱线配色、提花图案及品牌织唛。';
 }else if(slug.includes('wedding')||slug.includes('formal')||nameLower.includes('wedding')||nameLower.includes('dress')){
  craftEn='Delicate tulle, lace, and satin finishing with secure D-ring/closure details; supports boutique hangtags and gift-ready packaging.';
  craftZh='网纱、蕾丝与缎面礼服工艺，兼顾牵引 D 环与穿脱便利性；支持精品吊牌与礼盒包装定制。';
 }else if(slug.includes('porch-goose')||nameLower.includes('goose')){
  craftEn='Sized for standard 23-inch concrete or plastic lawn/porch geese; weather-friendly fabric options for seasonal retail rotation.';
  craftZh='适配欧美标准 23 英寸庭院门廊鹅摆件；支持四季节日主题面料与混批组合。';
 }
 return {
  uniqueSpecs: [
   {label:isZh?'款号 / 类目':'Style Code / Category',value:`${product.code} · ${(isZh?primaryCat?.zh:primaryCat?.en)||(isZh?'宠物服装':'Pet Apparel')}`},
   {label:isZh?'可选尺码':'Available Sizes',value:sizes.length?sizes.join(', '):(isZh?'按款式常规全码':'Standard pet apparel sizing')},
   {label:isZh?'可选配色':'Color Options',value:colors.length?colors.join(', '):(isZh?'多色可选':'Assorted wholesale colors')},
   {label:isZh?'定制与工艺适配':'Customization & Craft',value:isZh?craftZh:craftEn},
  ],
  commonTerms: [
   {label:isZh?'批发与定制起订量':'Wholesale & OEM MOQ',value:isZh?'现货目录每款 100 件起（可混码）；现有款贴牌 500 件起；全新开发 2,000 件起':'Catalog wholesale: 100 pcs/style (mix sizes) · Private label: 500 pcs · Custom OEM: 2,000 pcs'},
   {label:isZh?'打样与选品核对':'Sampling & Order Guidance',value:isZh?'支持先选参考款核对实物样衣、面料克重与具体尺码表，再确认大货排期':'Request a sample check or confirm style-specific measurement charts and fabric specs before bulk production.'},
  ],
 };
}

function relevantGuidesFor(primaryCat,product,lang){
 const isZh=lang==='zh';
 const slug=primaryCat?.slug||'';
 const nameLower=(product?.nameEn||'').toLowerCase();
 const list=[];
 if(slug.includes('blank')||nameLower.includes('blank')||nameLower.includes('diy')){
  list.push({href:'/guides/blank-dog-clothes-customization',label:isZh?'空白宠物服装印花与刺绣定制指南':'Blank Dog Clothes Customization Guide'});
  list.push({href:'/guides/blank-dog-hoodies-dtf-htv-printing-guide',label:isZh?'空白狗卫衣 DTF 与热转印适配指南':'DTF & HTV Printing Guide for Blank Dog Hoodies'});
 }
 if(slug.includes('porch-goose')||nameLower.includes('goose')){
  list.push({href:'/guides/porch-goose-outfits-wholesale-guide',label:isZh?'门廊鹅服饰批发选购指南':'Porch Goose Outfits Wholesale Guide'});
  list.push({href:'/guides/waterproof-windproof-23-inch-porch-goose-outfits-guide',label:isZh?'23 寸防水防风门廊鹅工艺指南':'Waterproof 23-Inch Porch Goose Guide'});
  list.push({href:'/guides/23-inch-concrete-vs-plastic-porch-goose-fit-guide',label:isZh?'23 寸水泥鹅与塑料鹅版型对比':'23-Inch Concrete vs Plastic Goose Fit Guide'});
 }
 if(slug.includes('wedding')||slug.includes('formal')||nameLower.includes('wedding')||nameLower.includes('dress')){
  list.push({href:'/guides/wholesale-dog-wedding-dresses-guide',label:isZh?'宠物婚纱与礼服批发指南':'Wholesale Dog Wedding Dresses Guide'});
 }
 list.push({href:'/guides/pet-apparel-sizing-guide',label:isZh?'全犬种宠物服装尺码标准表':'Full Dog Breed Sizing Chart & Fit Guide'});
 list.push({href:'/guides/private-label-oem-pet-apparel',label:isZh?'品牌贴牌与 OEM / ODM 定制指南':'Private Label & OEM / ODM Guide'});
 return list.slice(0,6);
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

 const b2bSpecs=buildB2bSpecs(product,primaryCat,lang);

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
     <div className="detail-direct-contact">
      <span className="detail-direct-label">{t('Ask about this style')}</span>
      <div className="detail-direct-actions">
       <a className="detail-direct-btn is-whatsapp" href={whatsappHref({lang,product})} target="_blank" rel="noopener noreferrer" {...directContactAttrs('whatsapp',product,lang)}><WhatsappLogo size={17}/><span>{t('WhatsApp this style')}</span></a>
       <a className="detail-direct-btn is-email" href={emailHref({lang,product})} {...directContactAttrs('email',product,lang)}><Envelope size={17}/><span>{t('免注册快速询价','Quick Inquiry')}</span></a>
      </div>
     </div>
     <QuickSelect p={{...product,quotationRules:rules}} t={t} lang={lang} add={add} notify={notify}/>
     <a className="detail-contact" href="#/contact">{t('Need help? Contact us')}</a>
    </div>
   </div>

   <section className="section product-b2b-specs" aria-labelledby="b2b-specs-title">
    <div className="section-heading">
     <h2 id="b2b-specs-title">{lang==='zh'?'批发采购与 OEM 定制规格':'Wholesale & OEM / ODM Specifications'}</h2>
     <a href="/oem-odm">{lang==='zh'?'查看 OEM / ODM 服务':'OEM / ODM Services'}</a>
    </div>
    <dl className="product-specs-grid">
     {b2bSpecs.uniqueSpecs.map(row=><div className="product-spec-item" key={row.label}>
      <dt>{row.label}</dt>
      <dd>{row.value}</dd>
     </div>)}
    </dl>
    <details className="size-guide product-common-terms">
     <summary>{lang==='zh'?'批发起订量与打样说明（100 / 500 / 2,000 件阶梯）':'Wholesale MOQ & Sampling Terms (100 / 500 / 2,000 pcs)'}</summary>
     <dl className="product-specs-grid product-common-terms-grid">
      {b2bSpecs.commonTerms.map(row=><div className="product-spec-item" key={row.label}>
       <dt>{row.label}</dt>
       <dd>{row.value}</dd>
      </div>)}
     </dl>
    </details>
    <div className="product-guide-links">
     <span className="eyebrow">{lang==='zh'?'相关采购与尺码指南':'RELEVANT WHOLESALE GUIDES'}</span>
     <div className="product-guide-list">
      {relevantGuidesFor(primaryCat,product,lang).map(g=><a className="text-link" key={g.href} href={g.href}>{g.label}</a>)}
     </div>
    </div>
   </section>

   {related.length>0&&<section className="section product-related" aria-labelledby="related-styles-title">
    <div className="section-heading">
     <h2 id="related-styles-title">{lang==='zh'?'更多推荐款式 — You May Also Like':`${t('Related styles')} — You May Also Like`}</h2>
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
