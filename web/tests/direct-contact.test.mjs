import test from 'node:test';
import assert from 'node:assert/strict';
import {build} from 'esbuild';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';

const require = createRequire(import.meta.url);
globalThis.document = {documentElement: {lang: 'en'}};
globalThis.location = {hash: '#/collection', pathname: '/collection', search: '', origin: 'https://petcircle.test'};

const {outputFiles} = await build({
  stdin: {
    contents: `
      import React from 'react';
      import {renderToStaticMarkup} from 'react-dom/server';
      import {whatsappHref, emailHref, gmailComposeHref} from './src/direct-contact.js';
      import {ProductCard, Contact} from './src/pages.jsx';
      import {ProductModal} from './src/customer.jsx';
      import {ProductPage} from './src/product-page.jsx';
      import {DirectContactModal} from './src/contact.jsx';
      import {App} from './src/App.jsx';
      import {translator} from './src/i18n.js';
      export {whatsappHref, emailHref, gmailComposeHref};
      export const renderDirectModal = (mode, product, lang) => renderToStaticMarkup(React.createElement(DirectContactModal, {mode, product, lang, source: 'collection', t: translator(lang), close: () => {}}));
      export const renderCard = (p, lang) => renderToStaticMarkup(React.createElement(ProductCard, {p, lang, t: translator(lang), open: () => {}, add: () => {}, notify: () => {}}));
      export const renderModal = (p, lang) => renderToStaticMarkup(React.createElement(ProductModal, {p, lang, t: translator(lang), close: () => {}, add: () => {}, notify: () => {}}));
      export const renderPage = (p, lang) => renderToStaticMarkup(React.createElement(ProductPage, {code: p.code, initialProduct: p, initialRelatedProducts: [p], categories: [], lang, t: translator(lang), add: () => {}, notify: () => {}}));
      export const renderContact = (lang) => renderToStaticMarkup(React.createElement(Contact, {lang, t: translator(lang), notify: () => {}}));
      export const renderApp = (route) => renderToStaticMarkup(React.createElement(App, {initialPublicRoute: route, initialCategories: [], initialProducts: {products: [], total: 0, pages: 1}}));
    `,
    resolveDir: fileURLToPath(new URL('..', import.meta.url))
  },
  bundle: true,
  platform: 'node',
  format: 'cjs',
  loader: {'.css': 'empty'},
  write: false,
  external: ['react', 'react-dom/server']
});

const mod = {exports: {}};
new Function('require', 'module', 'exports', outputFiles[0].text)(require, mod, mod.exports);

const sample = {
  code: 'PC-2408',
  nameZh: '法兰绒睡衣',
  nameEn: 'Flannel Dog Pajamas',
  currency: 'USD',
  inStock: true,
  image: '/main.jpg',
  images: ['/main.jpg'],
  variants: [{sku: 'PC-2408-S', size: 'S', color: '米色', colorEn: 'Beige', inStock: true, price: 4.2, tiers: [4.2, 4.0, 3.8]}]
};

test('WhatsApp 与邮件直连链接支持四语通用与带款号预填', () => {
  for (const lang of ['en', 'zh', 'ru', 'es']) {
    const waGeneral = mod.exports.whatsappHref({lang});
    assert(waGeneral.startsWith('https://wa.me/85284831068?text='));
    const waProduct = mod.exports.whatsappHref({lang, product: sample});
    assert(waProduct.includes('PC-2408'));
    const mailGeneral = mod.exports.emailHref({lang});
    assert(mailGeneral.startsWith('mailto:levenwong@foxmail.com?subject='));
    const mailProduct = mod.exports.emailHref({lang, product: sample});
    assert(mailProduct.includes('PC-2408'));
  }
});

test('产品卡片右下角挂 WhatsApp 与邮件浮标，且不嵌套在 button 内', () => {
  const html = mod.exports.renderCard(sample, 'en');
  assert(html.includes('product-photo-wrap'));
  assert(html.includes('product-card-concierge'));
  assert(html.includes('https://wa.me/85284831068?text='));
  assert(html.includes('mailto:levenwong@foxmail.com?subject='));
  assert(html.includes('PC-2408'));
  assert(html.includes('</button><div class="product-card-concierge">'));
});

test('产品详情弹窗与详情页包含带款号直连区并保留原联系入口', () => {
  for (const html of [mod.exports.renderModal(sample, 'zh'), mod.exports.renderPage(sample, 'en')]) {
    assert(html.includes('detail-direct-contact'));
    assert(html.includes('https://wa.me/85284831068?text='));
    assert(html.includes('mailto:levenwong@foxmail.com?subject='));
    assert(html.includes('PC-2408'));
    assert(html.includes('detail-contact'));
  }
});

test('联系页与整站前台提供顶栏、页脚、悬浮直连，后台隐藏悬浮与顶栏入口', () => {
  const contactHtml = mod.exports.renderContact('en');
  assert(contactHtml.includes('https://wa.me/85284831068?text='));
  assert(contactHtml.includes('mailto:levenwong@foxmail.com?subject='));

  const frontHtml = mod.exports.renderApp('collection');
  assert(frontHtml.includes('header-whatsapp-link'));
  assert(frontHtml.includes('floating-whatsapp'));
  assert(frontHtml.includes('WhatsApp +852 8483 1068'));

  const adminHtml = mod.exports.renderApp('admin');
  assert(!adminHtml.includes('header-whatsapp-link'));
  assert(!adminHtml.includes('floating-whatsapp'));
});

test('电脑端 WhatsApp 弹窗含二维码容器、预填话术与网页版/复制兜底；邮件弹窗含 Gmail、复制邮箱与带款号站内表单', () => {
  const waModal = mod.exports.renderDirectModal('whatsapp', {code: 'PC-2408', displayName: 'Flannel Dog Pajamas'}, 'en');
  assert(waModal.includes('direct-qr-box'));
  assert(waModal.includes('Open WhatsApp Web'));
  assert(waModal.includes('PC-2408'));
  assert(waModal.includes('+852 8483 1068'));

  const mailModal = mod.exports.renderDirectModal('email', {code: 'PC-2408', displayName: '法兰绒睡衣'}, 'zh');
  assert(mailModal.includes('levenwong@foxmail.com'));
  assert(mailModal.includes('mail.google.com/mail/?view=cm'));
  assert(mailModal.includes('PC-2408'));
  assert(mailModal.includes('type="submit"'));
});

test('App 中 DirectContactModal 位于 ProductModal 之后，确保从产品弹窗点开时永远在最顶层', async () => {
  const fs = await import('node:fs');
  const appSrc = fs.readFileSync(new URL('../src/App.jsx', import.meta.url), 'utf8');
  assert(appSrc.indexOf('<DirectContactModal') > appSrc.indexOf('<ProductModal'));
});
