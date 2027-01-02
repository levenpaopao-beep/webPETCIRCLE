import React from 'react';
import {ArrowRight,Envelope,WhatsappLogo} from '@phosphor-icons/react';
import {FactoryVideoSection} from './factory-video';
import {FactorySpecsSection} from './factory-specs';

const workflow=[
 ['module-06-approval-leven-blue-shirt-v1.png','样品确认','Sample approval','核对版型、尺寸、配色与工艺，集中确认修改意见后再推进生产。','Review fit, measurements, colors and construction. Agree on revisions before moving to production.'],
 ['module-07-production-review-leven-beige-v1.png','生产跟进与成品检查','Production review','跟进生产细节，核对缝制、标签与成品的一致性。','Follow up on production details and review stitching, labels and finished-garment consistency.'],
 ['module-08-packing-leven-gray-v1.png','装箱与出货确认','Packing & dispatch review','核对尺码组合、包装与装箱资料，具体出货安排联系确认。','Review size assortments, packaging and carton details. Confirm dispatch arrangements directly.']
];
const services=[
 ['现有款贴牌','Make an existing style your own','先选中喜欢的版型，再加入你的品牌标签、吊牌与包装。适合希望从成熟款式起步的宠物店、零售商和电商品牌。','Start with a style you like, then explore your own labels, hangtags and packaging. A practical starting point for pet shops, retailers and online brands.','现有款每款500件起，最多混5个尺码。','Existing styles: from 500 pieces per style, up to 5 sizes.'],
 ['来图打样','Turn a reference into a sample','一张草图、一组参考图，或一个想解决的穿着问题，都可以成为起点。一起梳理面料、配色、版型、图案与穿脱细节，再推进样品。','A sketch, a mood board or a fit problem can be the starting point. We work through fabrics, colors, construction, artwork and ease of dressing before sampling.','全新款每款2,000件起，最多混5个尺码。','New styles: from 2,000 pieces per style, up to 5 sizes.'],
 ['来样报价','Build on a physical sample','提供实物样品，我们评估用料、结构和工艺，并沟通需要保留或调整的细节，让报价建立在具体产品需求上。','Share a physical sample so we can assess materials, construction and workmanship. Tell us what to keep and what to change for a quotation based on a clear product brief.','寄样方式、打样费用与交期联系确认。','Contact us to confirm shipping, sampling fees and timing.'],
 ['系列设计开发','Create a collection with a point of view','围绕目标市场、季节和品牌风格，讨论能够相互搭配的款式与配色。从日常基础款到节日系列，让单品形成更完整的品牌表达。','Develop related styles and colors around your market, season and brand identity. From everyday essentials to festive collections, give your range a coherent visual direction.','可带目标价位、销售渠道和上市计划来沟通。','Bring your target price, sales channel and launch plan to the discussion.']
];
const examples=[
 {image:'sweatshirts.jpg',title:['宠物店的第一组自有品牌产品','A pet shop’s first private-label range'],brief:['希望门店拥有带自己品牌标识的日常服装，从现有款式开始。','A shop wants everyday clothing with its own identity, starting from existing styles.'],plan:['选定基础卫衣，讨论品牌领标、吊牌与包装；用统一的品牌色串联整组产品。','Select a sweatshirt style and discuss branded neck labels, hangtags and packaging, with a consistent color direction.'],deliver:['款式与尺码清单、品牌辅料确认、贴牌样品及生产报价。','A style and size brief, branding details, a private-label sample and a production quotation.'],tags:[['领标','Neck label'],['吊牌','Hangtag'],['品牌包装','Branded packaging']]},
 {image:'coats.jpg',title:['海外品牌的秋冬户外系列','An outdoor winter range for a brand'],brief:['希望围绕户外场景开发外套，关注穿脱、活动空间与系列配色。','A brand wants outerwear for outdoor use, with attention to dressing, movement and coordinated colors.'],plan:['从参考图与目标尺寸出发，讨论面料、开合方式和图案位置；通过样品确认版型与细节。','Work from reference images and target measurements to discuss fabric, closures and artwork placement, then review fit and details through sampling.'],deliver:['开发要点、面辅料选择、样衣修改意见及确认后的大货报价。','A development brief, material options, sample revision notes and a production quotation after specification confirmation.'],tags:[['版型开发','Fit development'],['专属配色','Custom colors'],['样衣确认','Sample review']]},
 {image:'knitwear.jpg',title:['节日主题的针织小系列','A seasonal knitwear capsule'],brief:['希望为节日准备一组视觉统一、适合陈列和拍摄的产品。','A retailer wants a coordinated festive range for merchandising and product photography.'],plan:['围绕一个主题讨论针织图案、配色与点缀方式，让不同款式保持一致的系列感。','Explore knit motifs, colors and finishing around one theme so different styles feel part of the same collection.'],deliver:['主题与配色方案、样品确认、尺码组合及生产报价。','A theme and color brief, sample approval, a size assortment and a production quotation.'],tags:[['主题图案','Themed motifs'],['针织开发','Knit development'],['系列搭配','Range coordination']]}
];
const conversation=[
 ['客户需求','Your brief','我们想做自己的秋冬系列，有参考图片，希望使用品牌配色和领标。','We’re planning a winter range. We have reference images and would like our brand colors and neck label.'],
 ['设计建议','Our development response','请发参考图、品牌标识和目标尺码。我们先梳理面料、版型与工艺，再确认打样方案和报价。','Please share your references, logo and target measurements. We’ll review fabrics, fit and construction before confirming a sampling proposal and quotation.'],
 ['样品确认','Sample review','先核对颜色、尺寸、图案位置和标签细节；需要修改的地方集中确认，再推进生产。','Review colors, measurements, artwork placement and labels together. Agree on any revisions before moving to production.']
];
export function OEM({t}){return <>
 <div className="page-shell oem-page">
  <section className="oem-intro oem-intro-banner"><div><span className="eyebrow">{t("PRIVATE LABEL & CUSTOM DEVELOPMENT")}</span><h1>{t("Your next collection.\nYour name on it.")}</h1><p>{t("Bring a reference, a sample or an idea.\nDevelop pet clothing around your brand,\nfrom the first conversation to production.")}</p><div className="oem-hero-actions"><a className="btn" href="#/contact">{t("Discuss your project")}</a><a className="btn secondary" href="#oem-services" onClick={e=>{e.preventDefault();document.getElementById('oem-services')?.scrollIntoView({behavior:'smooth'})}}>{t("Explore our services")}</a></div></div><figure><img src="/oem/hero-leven-linen-approved-v1.png" alt={t("Illustrative scene of Leven discussing a pet clothing sample with a buyer")}/><figcaption>{t("ILLUSTRATIVE SCENE")}</figcaption></figure></section>
  <section className="oem-section" id="oem-services"><div className="section-heading"><div><span className="eyebrow">{t("FIND YOUR STARTING POINT")}</span><h2>{t("Bring the idea. Let’s work through the details.")}</h2></div></div><div className="service-grid">{services.map(([z,e,zp,ep,zm,em],i)=><article key={e}><span>0{i+1}</span><h3>{t(z,e)}</h3><p>{t(zp,ep)}</p><strong className="oem-minimum">{t(zm,em)}</strong></article>)}</div></section>
  <FactorySpecsSection t={t} variant="oem"/>
  <section className="oem-section" id="oem-examples"><div className="section-heading"><div><span className="eyebrow">{t("ILLUSTRATIVE CONCEPTS · NOT CLIENT PROJECTS")}</span><h2>{t("Different brands. Different possibilities.")}</h2></div></div><div className="oem-examples oem-example-text-only">{examples.map((x,i)=><article className="oem-example" key={i}><div className="oem-example-copy"><span className="eyebrow">{t("CONCEPT")} 0{i+1}</span><h3>{t(...x.title)}</h3><dl>{[[['需求','The brief'],x.brief],[['定制思路','The approach'],x.plan],[['可沟通的交付内容','Proposed scope'],x.deliver]].map(([label,value])=><div key={label[1]}><dt>{t(...label)}</dt><dd>{t(...value)}</dd></div>)}</dl><div className="oem-tags">{x.tags.map(tag=><span key={tag[1]}>{t(...tag)}</span>)}</div></div></article>)}</div></section>
  <section className="oem-dialogue oem-section"><div><span className="eyebrow">{t("ILLUSTRATIVE EXCHANGE · NOT A CLIENT CONVERSATION")}</span><h2>{t("You don’t need a finished design to start.")}</h2><p>{t("Tell us who you sell to, how the product will be worn and the look you have in mind. We’ll work through the questions with you, one decision at a time.")}</p><a className="text-link" href="#/contact">{t("Discuss your design")}<Envelope size={19}/></a></div><figure className="oem-conversation" aria-label={t("Illustrative customization exchange")}><figcaption>{t("BRIEF → PROPOSAL → REVIEW | ILLUSTRATION")}</figcaption>{conversation.map(([z,e,zp,ep],i)=><div className={'oem-message '+(i===1?'reply':'')} key={e}><strong>{t(z,e)}</strong><p>{t(zp,ep)}</p></div>)}</figure></section>
  <section className="oem-section process"><div className="section-heading"><div><span className="eyebrow">{t("FROM APPROVAL TO DISPATCH")}</span><h2>{t("Care in every stage.")}</h2></div></div><div className="oem-workflow">{workflow.map(([file,z,e,zp,ep],i)=><article key={file}><span className="eyebrow">0{i+1}</span><h3>{t(z,e)}</h3><p>{t(zp,ep)}</p></article>)}</div><p>{t("Materials, construction, packaging, sampling fees, custom sizing and timing are confirmed for your specific project.")}</p></section>
  <section className="oem-section">
   <div className="section-heading">
    <div>
     <span className="eyebrow">{t("重点品类与贴牌指南", "COLLECTIONS & SOURCING GUIDES")}</span>
     <h2>{t("按品类与工艺快速查看批发专题", "Explore wholesale collections and customization guides")}</h2>
    </div>
   </div>
   <div className="home-b2b-grid">
    <a href="/collection/blank-dog-clothes">{t("空白宠物坯衣批发", "Blank Dog Clothes Wholesale")}</a>
    <a href="/collection/porch-goose-outfits">{t("23 寸门廊鹅服饰批发", "23-Inch Porch Goose Outfits Wholesale")}</a>
    <a href="/collection/dog-overalls-jumpsuits">{t("宠物背带裤与四脚衣批发", "Wholesale Dog Overalls & Jumpsuits")}</a>
    <a href="/collection/dog-knitwear-sweaters">{t("宠物针织毛衣批发", "Wholesale Dog Knitwear Sweaters")}</a>
    <a href="/collection/dog-wedding-formal-wear">{t("宠物婚纱礼服批发", "Wholesale Dog Wedding Dresses")}</a>
    <a href="/guides/pet-apparel-sizing-guide">{t("全犬种宠物服装尺码标准", "Pet Apparel Sizing Chart")}</a>
    <a href="/guides/blank-dog-hoodies-dtf-htv-printing-guide">{t("空白狗卫衣 DTF/热转印工艺", "DTF & HTV Printing on Blank Dog Hoodies")}</a>
    <a href="/guides/cotton-vs-fleece-blank-dog-clothes">{t("全棉与抓绒空白狗衣面料对比", "Cotton vs. Fleece Blank Dog Apparel")}</a>
    <a href="/guides/start-pet-apparel-brand-500-pcs-private-label">{t("500 件起宠物服装贴牌建牌指南", "500-Piece Private Label Pet Brand Guide")}</a>
    <a href="/guides/blank-dog-apparel-size-ratio-wholesale-ordering">{t("XS–5XL 宠物服装批发尺码配比", "XS–5XL Wholesale Size Ratio Ordering")}</a>
   </div>
  </section>
  <FactoryVideoSection t={t} variant="oem"/>
 </div>
 <section className="contact-band oem-contact"><span className="eyebrow">{t("LET’S MAKE IT SPECIFIC")}</span><h2>{t("Let’s discuss your next collection.")}</h2><p>{t("Share a reference or sample, an estimated quantity and your market or launch window. Still exploring? We can start there too.")}</p><div className="contact-cta"><a className="btn" href="#/contact"><WhatsappLogo size={20}/>{t("Contact us")}</a><a className="btn secondary" href="#/contact"><Envelope size={20}/>{t("Leave your details")}</a></div><a className="text-link" href="#/contact">{t("WeChat & other contact details")}<ArrowRight size={18}/></a></section>
 </>}
