import React,{useState} from 'react';
import {Play} from '@phosphor-icons/react';

const FILMS=[
 {
  id:'factory-showcase',
  src:'/video/petcircle-factory-showcase-16x9.mp4',
  poster:'/video/petcircle-factory-showcase-16x9-poster.jpg',
  titleKey:'Full-Chain Manufacturing Overview',
  playKey:'Play Full-Chain Manufacturing Overview',
  altKey:'PETCIRCLE full-chain pet apparel manufacturing overview film',
  summaryKey:'Factory film summary',
 },
 {
  id:'flannel-making',
  src:'/video/petcircle-flannel-making-16x9.mp4',
  poster:'/video/petcircle-flannel-making-16x9-poster.jpg',
  titleKey:'From Fabric to Finished Garment',
  playKey:'Play From Fabric to Finished Garment',
  altKey:'PETCIRCLE double-sided flannel pet garment production process film',
  summaryKey:'Flannel garment film summary',
 },
];

export function FactoryVideoSection({t,variant='about'}){
 const [playing,setPlaying]=useState({});
 const sectionClass=variant==='oem'?'oem-section factory-video-section':'section factory-video-section';
 return <section className={sectionClass} aria-label={t("Inside our factory")}>
  <div className="section-heading">
   <div>
    <span className="eyebrow">{t("FACTORY FILMS")}</span>
    <h2>{t("Inside our factory")}</h2>
   </div>
  </div>
  <div className="factory-video-grid">
   {FILMS.map(film=><article className="factory-video-card" key={film.id}>
    <div className="factory-video-frame">
     {playing[film.id]
      ?<video className="factory-video-player" controls autoPlay playsInline preload="metadata" poster={film.poster}>
        <source src={film.src} type="video/mp4"/>
       </video>
      :<button type="button" className="factory-video-cover" onClick={()=>setPlaying(prev=>({...prev,[film.id]:true}))} aria-label={t(film.playKey)}>
        <img src={film.poster} alt={t(film.altKey)} loading="lazy"/>
        <span className="factory-video-play" aria-hidden="true">
         <Play size={18} weight="fill"/>
         <span>{t("Watch Film")}</span>
        </span>
       </button>}
    </div>
    <h3 className="factory-video-title">{t(film.titleKey)}</h3>
    <p className="factory-video-caption">{t(film.summaryKey)}</p>
   </article>)}
  </div>
 </section>;
}
