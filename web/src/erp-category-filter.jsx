import React,{useEffect,useRef,useState} from 'react';
import './erp-category-filter.css';

export function AdminErpCategoryFilter({categories,value,onChange}){
 const [open,setOpen]=useState(false),[expanded,setExpanded]=useState(new Set());
 const root=useRef(null),trigger=useRef(null);
 const close=()=>setOpen(false);
 useEffect(()=>{
  if(!open)return;
  const outside=e=>{if(!root.current?.contains(e.target))close()};
  const key=e=>{if(e.key==='Escape'){close();trigger.current?.focus()}};
  document.addEventListener('pointerdown',outside);document.addEventListener('keydown',key);
  return()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',key)};
 },[open]);
 const selected=categories.find(c=>c.id===value);
 const choose=id=>{onChange(id);close();trigger.current?.focus()};
 const children=parent=>categories.filter(c=>String(c.parentId||'0')===parent);
 const branch=(items)=><ul>{items.map(c=>{
  const nested=children(c.id),isExpanded=expanded.has(c.id);
  return <li key={c.id}><div className="erp-category-row">
   {nested.length?<button type="button" className="erp-category-toggle" aria-label={(isExpanded?'收起':'展开')+c.name} aria-expanded={isExpanded} onClick={()=>setExpanded(old=>{const next=new Set(old);next.has(c.id)?next.delete(c.id):next.add(c.id);return next})}>{isExpanded?'▾':'▸'}</button>:<span className="erp-category-spacer"/>}
   <button type="button" className="erp-category-name" aria-current={value===c.id?'true':undefined} title={c.path} onClick={()=>choose(c.id)}>{c.name}</button>
  </div>{isExpanded&&nested.length>0?branch(nested):null}</li>
 })}</ul>;
 return <div className="erp-category-filter" ref={root}>
  <button type="button" ref={trigger} className="erp-category-trigger" aria-label={'按 ERP 分类筛选'} aria-expanded={open} title={selected?.path} onClick={()=>{setExpanded(new Set());setOpen(!open)}}>{selected?.name||'全部 ERP 分类'}<span aria-hidden="true">▾</span></button>
  {open&&<div className="erp-category-popup" aria-label={'ERP 分类'}><button type="button" className="erp-category-all" onClick={()=>choose('')}>{'全部 ERP 分类'}</button>{branch(categories.filter(c=>!c.parentId||c.parentId==='0'||!categories.some(p=>p.id===c.parentId)).sort((a,b)=>Number(a.name==='无')-Number(b.name==='无')))}</div>}
 </div>;
}
