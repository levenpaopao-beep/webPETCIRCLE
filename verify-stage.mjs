import fs from 'node:fs/promises';
import path from 'node:path';

const stageDir = process.argv[2];
if (!stageDir) throw new Error('Usage: verify-stage.mjs <stageDir>');

const sitemap = await fs.readFile(path.join(stageDir, 'sitemap.xml'), 'utf8');
const locs = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1]);
if (locs.length < 70 || new Set(locs).size !== locs.length) {
  throw new Error(`Invalid sitemap URL count: ${locs.length}`);
}

const forbidden = ['InStock', 'OutOfStock', 'In Stock', 'Out of Stock', '有现货', '暂时缺货', '客人定制款', '客户定制款', '加加宠物', '加加定制款', '加加定做款', '/api/admin'];

for (const url of locs) {
  const rel = new URL(url).pathname;
  const htmlPath = path.join(stageDir, rel === '/' ? 'index.html' : path.join(rel.slice(1), 'index.html'));
  const html = await fs.readFile(htmlPath, 'utf8');
  if (!html.includes('/assets/index-DIGP-fyb.js') || !html.includes('/assets/index-B3bFhNs2.css')) {
    throw new Error(`${rel} missing expected JS/CSS asset links`);
  }
  for (const word of forbidden) {
    if (html.includes(word)) throw new Error(`${rel} leaked forbidden string: ${word}`);
  }
  if (rel.startsWith('/product/')) {
    const code = rel.slice('/product/'.length);
    const title = html.match(/<title>([^<]+)<\/title>/)?.[1] || '';
    if (title.includes(`${code} (${code})`)) {
      throw new Error(`${rel} has duplicate code title: ${title}`);
    }
    const lds = [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map(m => JSON.parse(m[1]));
    const prod = lds.find(x => x['@type'] === 'Product');
    if (!prod || prod.sku !== code || prod.offers?.availability !== undefined) {
      throw new Error(`${rel} invalid Product JSON-LD`);
    }
  }
}

const aboutHtml = await fs.readFile(path.join(stageDir, 'about', 'index.html'), 'utf8');
for (const jpg of ['sample-sewing-tidied-v2.jpg', 'embroidery-tidied-v2.jpg', 'knitting-tidied.jpg', 'sewing-line-tidied.jpg', 'finishing-tidied.jpg', 'warehouse-tidied.jpg']) {
  if (!aboutHtml.includes(`/media/production/${jpg}`)) {
    throw new Error(`about/index.html missing /media/production/${jpg}`);
  }
}
if (/-tidied[^"']*\.png/i.test(aboutHtml)) {
  throw new Error('about/index.html still references tidied .png');
}

const colUrls = locs.filter(u => new URL(u).pathname.startsWith('/collection/'));
if (colUrls.length === 0) {
  throw new Error('sitemap.xml missing /collection/* URLs');
}
for (const colUrl of colUrls) {
  const colRel = new URL(colUrl).pathname.slice(1);
  const colHtml = await fs.readFile(path.join(stageDir, colRel, 'index.html'), 'utf8');
  if (Buffer.byteLength(colHtml, 'utf8') < 10000) {
    throw new Error(`${colRel}/index.html looks like an empty SPA shell (<10KB)`);
  }
  if (!colHtml.includes('/product/')) {
    throw new Error(`${colRel}/index.html missing /product/ internal links`);
  }
  const colLds = [...colHtml.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map(m => JSON.parse(m[1]));
  const colPageLd = colLds.find(x => x['@type'] === 'CollectionPage');
  const itemListLd = colLds.find(x => x['@type'] === 'ItemList');
  if (!colPageLd || !itemListLd || !Array.isArray(itemListLd.itemListElement) || !itemListLd.itemListElement.some(el => String(el.url || '').includes('/product/'))) {
    throw new Error(`${colRel}/index.html missing CollectionPage or ItemList with /product/ URLs`);
  }
}

console.log(`verify-stage OK: ${locs.length} pages verified (${colUrls.length} collection pages checked)`);
