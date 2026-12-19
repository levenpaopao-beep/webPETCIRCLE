import React from 'react';
import {factorySpecs} from './content';

export function FactorySpecsSection({t,variant='about'}){
 return <section className={variant==='oem'?'oem-section factory-specs-section':'section factory-specs-section'} id="factory-specifications">
  <div className="section-heading">
   <div>
    <span className="eyebrow">{t('工厂硬参数','FACTORY SPECIFICATIONS')}</span>
    <h2>{t('生产能力与合作参数一览','Manufacturing specifications at a glance')}</h2>
   </div>
  </div>
  <p className="factory-specs-intro">{t('面向宠物品牌商、零售门店与跨境电商买家的核心工厂信息与起订口径。','Key factory profile, in-house processes, and wholesale / OEM ordering parameters for global B2B pet apparel buyers.')}</p>
  <div className="factory-specs-wrap">
   <table className="factory-specs-table">
    <thead>
     <tr>
      <th scope="col">{t('项目','Specification')}</th>
      <th scope="col">{t('详情说明','Details')}</th>
     </tr>
    </thead>
    <tbody>
     {factorySpecs.map(([lz,le,vz,ve])=><tr key={le}>
      <th scope="row">{t(lz,le)}</th>
      <td>{t(vz,ve)}</td>
     </tr>)}
    </tbody>
   </table>
  </div>
 </section>;
}
