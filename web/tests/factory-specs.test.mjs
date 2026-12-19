import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {fileURLToPath} from 'node:url';
import {createServer} from 'vite';
import {translator} from '../src/i18n.js';
import {structuredDataFor} from '../src/public-routes.js';
import {factorySpecs} from '../src/content.js';

test('About 与 OEM 预渲染 HTML 包含完整明文工厂硬参数表且无未核实口径', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)),
    server: {middlewareMode: true, hmr: false, watch: null},
  });
  try {
    const {renderPublicPage} = await server.ssrLoadModule('/scripts/render-public-page.jsx');
    const {FactorySpecsSection} = await server.ssrLoadModule('/src/factory-specs.jsx');

    for (const route of ['about', 'oem']) {
      const html = renderPublicPage(route, {topicIndex: [], categories: []});
      assert.match(html, /<table class="factory-specs-table">/);
      assert.match(html, /Kunshan Jiayuan Garment &amp; Clothing Co\., Ltd\./);
      assert.match(html, /Kunshan, Jiangsu, China/);
      assert.match(html, /500 pieces per style/);
      assert.match(html, /2,000 pieces per style/);
      assert.match(html, /Confirmed per project/);
      assert.doesNotMatch(html, /\b(ISO\s*\d+|BSCI|Sedex|OEKO-TEX|Out of Stock)\b/i);
    }

    const zhHtml = renderToStaticMarkup(
      React.createElement(FactorySpecsSection, {t: translator('zh'), variant: 'about'}),
    );
    assert.match(zhHtml, /昆山加元服装服饰有限公司/);
    assert.match(zhHtml, /每款 500 件起/);
    assert.match(zhHtml, /每款 2,000 件起/);
    assert.equal(factorySpecs.length, 12);
  } finally {
    await server.close();
  }
});

test('Organization JSON-LD 同步包含 areaServed、knowsAbout 与官方社媒 sameAs', () => {
  for (const route of ['about', 'oem']) {
    const entries = structuredDataFor(route);
    const org = entries.find(e => e['@type'] === 'Organization');
    assert.ok(org);
    assert.equal(org.areaServed, 'Worldwide');
    assert.ok(Array.isArray(org.knowsAbout) && org.knowsAbout.length >= 6);
    assert.ok(org.sameAs.includes('https://www.youtube.com/@PETCIRCLE-889'));
    assert.ok(org.sameAs.includes('https://www.pinterest.com/wangleven6005/'));
  }
});
