import React from 'react';
import {money} from './lib';
export function MinimumRule({rules,currency='USD',t}){
 if(!rules)return null;
 return <>{currency==='CNY'?t(`人民币整单至少 ${money(rules.cn.minimumOrderAmount,'CNY')}`,`CNY orders: ${money(rules.cn.minimumOrderAmount,'CNY')} minimum`):t(`每款至少 ${rules.usd.styleMoq} 件 · 整单至少 ${rules.usd.overallMoq} 件`,`Minimum ${rules.usd.styleMoq} pcs per style · ${rules.usd.overallMoq} pcs per order`)}</>;
}
export function TierRules({rules,currency='USD',t}){
 if(!rules)return null;
 const r=currency==='CNY'?rules.cn:rules.usd;
 const discount=rate=>Number(((1-rate)*100).toFixed(4));
 return <div className="price-tiers"><span>{t('基础批发价','Base wholesale price')}</span>{[2,3].map(n=><span key={n}>{currency==='CNY'?t(`整单满 ${money(r['tier'+n+'Amount'],'CNY')}，优惠 ${discount(r['tier'+n+'Rate'])}%`,`Orders of ${money(r['tier'+n+'Amount'],'CNY')} or more: ${discount(r['tier'+n+'Rate'])}% off`):t(`每款满 ${r['tier'+n+'Qty']} 件，优惠 ${discount(r['tier'+n+'Rate'])}%`,`${r['tier'+n+'Qty']}+ pcs per style: ${discount(r['tier'+n+'Rate'])}% off`)}</span>)}</div>;
}
export function OrderingGuide({rules,currency,t}){
 return <section className="ordering-guide"><h2>{t('订购说明','Ordering information')}</h2><ol>
 <li><MinimumRule rules={rules} currency={currency} t={t}/>{t('。同款颜色、尺码可混搭。','; colors and sizes may be mixed within each style.')}<TierRules rules={rules} currency={currency} t={t}/></li>
 <li>{t('按颜色和尺码填写所需数量，可修改数量或移除规格；数量变动后按对应阶梯重新计算报价。','Enter quantities by color and size. You can change quantities or remove a selection; prices are recalculated using the applicable quantity tier.')}</li>
 <li>{t('询价不核验、不预留库存。可供数量、交期需与我们联系确认。','An inquiry does not check or reserve stock. Contact us to confirm available quantities and lead times.')}</li>
 <li>{t('注册并登录后可生成报价，查看并下载 PDF 或 Excel；提交询价不代表完成付款或确认订单。','Register and sign in to generate a quotation and download it as PDF or Excel. Submitting an inquiry does not complete payment or confirm an order.')}</li>
 <li>{t('网站不收款。付款、运费、实际装箱及出货安排，均在联系确认后办理。','Payment is arranged offline. Please contact us to confirm payment, freight, final packing and shipping arrangements.')}</li>
 </ol></section>;
}
