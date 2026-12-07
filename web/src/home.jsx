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
  return <div className={'home-recommendations '+extraClass}>{products.map(p=><button type="button" className="home-recommendation-thumb" key={p.code} title={pname(p,lang)} aria-label={pname(p,lang)} onClick={()=>setProduct(p)}><img src={p.image} alt={pname(p,lang)} loading="lazy"/></button>)}{!products.length&&<a className="home-empty-recommendations" href={seriesHref(id)}>{loading?t('Loading collection…'):t('View Collection')}<ArrowRight size={16}/></a>}</div>;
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
 </div>;
}
