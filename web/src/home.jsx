import React,{useEffect,useState} from 'react';
import {ArrowRight} from '@phosphor-icons/react';
import {api,pname} from './lib';
import {routeHref} from './public-routes';

export const HOME_SERIES=[
 {id:'christmas',title:'Christmas Collection',short:'Christmas',subtitle:'Share Warmth. Share the Season.',altKey:'PETCIRCLE Christmas pet apparel collection'},
 {id:'halloween',title:'Halloween Collection',short:'Halloween',subtitle:'Little Costumes. Big Smiles.',altKey:'PETCIRCLE Halloween pet costumes collection'},
 {id:'costumes',title:'Costumes',short:'Costumes',subtitle:'Everyday Can Be a Little More Fun.',altKey:'PETCIRCLE pet costumes collection'},
 {id:'denim',title:'Denim',short:'Denim',subtitle:'Timeless Style for Everyday Adventures.',altKey:'PETCIRCLE denim pet jackets and apparel collection'},
 {id:'knitwear',title:'Knitwear',short:'Knitwear',subtitle:'Warm Hearts, in Every Season.',altKey:'PETCIRCLE knitted dog sweaters and knitwear collection'},
];
export const seriesHref=id=>routeHref('collection?series='+encodeURIComponent(id));
const photo=id=>'/home/'+id+'-pets-v2.jpg';
const seriesAlt=(id,t)=>t(HOME_SERIES.find(s=>s.id===id)?.altKey||'');
export function HomePage({t,lang,go,setProduct,notify,user,initialSections}){
 const [sections,setSections]=useState(initialSections||[]),[loading,setLoading]=useState(!initialSections);
 useEffect(()=>{let active=true;const fetchHome=()=>{setLoading(true);api('/home').then(d=>{if(active)setSections(d.sections)}).catch(e=>{if(active)notify(e)}).finally(()=>{if(active)setLoading(false)})};fetchHome();const timer=setInterval(fetchHome,900000);return()=>{active=false;clearInterval(timer)}},[user?.currency,user?.id,user?.isVip]);
 const recommendations=(id,extraClass='')=>{
  const products=sections.find(s=>s.id===id)?.products||[];
  return <div className={'home-recommendations '+extraClass}>{products.map(p=><a className="home-recommendation-thumb" key={p.code} href={routeHref('product/'+encodeURIComponent(p.code))} title={pname(p,lang)} aria-label={pname(p,lang)} onClick={e=>{if(!e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey&&e.button===0){e.preventDefault();setProduct(p);}}}><img src={p.image} alt={pname(p,lang)} loading="lazy"/></a>)}{!products.length&&<a className="home-empty-recommendations" href={seriesHref(id)}>{loading?t('Loading collection…'):t('View Collection')}<ArrowRight size={16}/></a>}</div>;
 };
 const teaser=(id,title,copy)=> <a className={'home-teaser home-teaser-'+id} href={seriesHref(id)}><img src={photo(id)} alt={seriesAlt(id,t)}/><div><h2>{t(title)}</h2>{copy&&<p>{t(copy)}</p>}<span>{t('View Collection')}<ArrowRight size={14}/></span></div></a>;
 return <div className="home-editorial home-reference-confirmed">
  <section className="home-campaigns" aria-label={t('PETCIRCLE brand campaign')}>
   <div className="home-campaign-side">{teaser('christmas','Holiday Joy Together','')}{teaser('halloween','Spooky Fun Times','')}</div>
   <div className="home-hero"><img className="home-hero-image" src="/home/hero-multi-pets-v2.jpg" alt={t('A Warm Moment Together')}/><div className="home-hero-copy"><span className="eyebrow">{t('PET APPAREL WHOLESALE')}</span><h1>{t('Made for life together.')}</h1><p>{t('Original collections. Thoughtful design.')}</p><button className="btn" onClick={()=>go('collection')}>{t('Explore the collection [探索现货系列]')}<ArrowRight size={18}/></button></div></div>
   <div className="home-campaign-side">{teaser('denim','Everyday Looks','')}{teaser('knitwear','Cozy All Season','')}</div>
  </section>
  <nav className="home-category-rail section" aria-label={t('Product categories')}>{HOME_SERIES.map(s=><a href={seriesHref(s.id)} key={s.id}><img src={photo(s.id)} alt={t(s.altKey)}/><span>{t(s.short)}</span></a>)}</nav>
  <section className="section home-holidays"><div className="section-heading"><div><h2>{t('Holiday Collections')}</h2><p>{t('Make Every Season More Special for Pets.')}</p></div><a href={routeHref('collection')}>{t('View Collection')}<ArrowRight size={18}/></a></div><div className="home-holiday-grid">{HOME_SERIES.slice(0,2).map(s=><article className={'home-holiday home-holiday-'+s.id} key={s.id}><a className="home-holiday-poster" href={seriesHref(s.id)}><img src={photo(s.id)} alt={t(s.altKey)} loading="lazy"/><div className="home-holiday-copy"><h3>{t(s.title)}</h3><p>{t(s.subtitle)}</p></div></a>{recommendations(s.id,'home-holiday-recommendations')}</article>)}</div></section>
  {HOME_SERIES.slice(2).map(s=><section className={'section home-lifestyle home-lifestyle-'+s.id} key={s.id}><div className="section-heading"><div><h2>{t(s.short)}</h2><p>{t(s.subtitle)}</p></div><a href={seriesHref(s.id)}>{t('View Collection')}<ArrowRight size={18}/></a></div><div className="home-row-body"><a className="home-lifestyle-poster" href={seriesHref(s.id)}><img src={photo(s.id)} alt={t(s.altKey)} loading="lazy"/><div><h3>{t(s.id==='costumes'?'Costumes for Every Personality':s.id==='denim'?'Denim Is Always a Good Idea':'Knitwear Comfort Looks Good')}</h3><span className="btn small">{t('View Collection')}<ArrowRight size={16}/></span></div></a>{recommendations(s.id,'home-row-recommendations')}</div></section>)}
  <section className="section home-b2b-links" aria-label={lang==='zh'?'核心批发专题与定制指南':'Wholesale Collections & OEM Guides'}>
   <div className="section-heading">
    <div>
     <h2>{lang==='zh'?'核心批发专题与 OEM 定制指南':'Wholesale Collections & OEM/ODM Guides'}</h2>
     <p>{lang==='zh'?'Kunshan Jiayuan Garment & Clothing Co., Ltd. · 100 件起混批 · 500 件贴牌 · 2,000 件定制':'Direct B2B pet clothing factory in Kunshan, China · 100 pcs catalog wholesale · 500 pcs private label · 2,000 pcs custom OEM'}</p>
    </div>
    <a href="/oem-odm">{lang==='zh'?'OEM / ODM 定制':'OEM / ODM Services'}<ArrowRight size={18}/></a>
   </div>
   <div className="home-b2b-grid">
    <a href="/collection/blank-dog-clothes">{lang==='zh'?'空白宠物坯衣批发':'Blank Dog Clothes Wholesale'}</a>
    <a href="/collection/porch-goose-outfits">{lang==='zh'?'23 寸门廊鹅服饰批发':'23-Inch Porch Goose Outfits Wholesale'}</a>
    <a href="/collection/dog-overalls-jumpsuits">{lang==='zh'?'宠物背带裤与四脚衣批发':'Wholesale Dog Overalls & Jumpsuits'}</a>
    <a href="/collection/dog-knitwear-sweaters">{lang==='zh'?'宠物针织毛衣批发':'Wholesale Dog Knitwear Sweaters'}</a>
    <a href="/collection/dog-wedding-formal-wear">{lang==='zh'?'宠物婚纱礼服批发':'Wholesale Dog Wedding Dresses'}</a>
    <a href="/collection/christmas-dog-clothes">{lang==='zh'?'圣诞宠物服装批发':'Christmas Dog Clothes Wholesale'}</a>
    <a href="/collection/halloween-dog-costumes">{lang==='zh'?'万圣节宠物变身装':'Halloween Dog Costumes'}</a>
    <a href="/guides/pet-apparel-sizing-guide">{lang==='zh'?'全犬种宠物服装尺码标准':'Pet Apparel Sizing Chart'}</a>
    <a href="/guides/blank-dog-clothes-customization">{lang==='zh'?'空白狗衣印花刺绣指南':'Blank Dog Clothes Customization'}</a>
    <a href="/guides/blank-dog-hoodies-dtf-htv-printing-guide">{lang==='zh'?'空白狗卫衣 DTF/热转印工艺':'DTF & HTV Printing on Blank Dog Hoodies'}</a>
    <a href="/guides/cotton-vs-fleece-blank-dog-clothes">{lang==='zh'?'全棉与抓绒空白狗衣面料对比':'Cotton vs. Fleece Blank Dog Apparel'}</a>
    <a href="/guides/start-pet-apparel-brand-500-pcs-private-label">{lang==='zh'?'500 件起宠物服装贴牌建牌指南':'500-Piece Private Label Pet Brand Guide'}</a>
    <a href="/guides/blank-dog-apparel-size-ratio-wholesale-ordering">{lang==='zh'?'XS–5XL 宠物服装批发尺码配比':'XS–5XL Wholesale Size Ratio Ordering'}</a>
    <a href="/oem-odm">{lang==='zh'?'工厂 OEM / ODM 贴牌合作':'OEM / ODM Pet Clothing Factory'}</a>
   </div>
  </section>
 </div>;
}
