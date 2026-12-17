import {existsSync} from 'node:fs';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from 'vite';
import {categoryById} from '../src/category-seo.js';
import {GUIDES} from '../src/guides-data.js';
import {pageMetaFor, publicOrigin, publicPages, structuredDataFor} from '../src/public-routes.js';

const root = fileURLToPath(new URL('..', import.meta.url));
const outDir = path.resolve(process.argv[2] || path.join(root, 'dist/client'));
const template = await readFile(path.join(outDir, 'index.html'), 'utf8');
if(!process.argv[2])await writeFile(path.join(root,'shell.html'),template);
const emptyRoot = '<div id="root"></div>';
if (!template.includes(emptyRoot)) throw new Error('Expected a fresh client build.');

const apiBase = (process.env.PETCIRCLE_PUBLIC_API || 'http://127.0.0.1:8790').replace(/\/$/, '');
if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(apiBase))throw Error('Local API required');
const TOP_PRODUCTS_LIMIT = 60;

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function serializeJsonLd(data) {
  return JSON.stringify(data).replace(/</g, '\\u003c');
}

async function fetchJson(url) {
  const response = await fetch(url, {headers: {Accept: 'application/json'}});
  if (!response.ok) throw new Error(`HTTP ${response.status} for ${url}`);
  return response.json();
}

async function mapConcurrent(items, limit, fn) {
  const results = new Array(items.length);
  let cursor = 0;
  await Promise.all(
    Array.from({length: Math.min(limit, items.length)}, async () => {
      while (cursor < items.length) {
        const index = cursor++;
        results[index] = await fn(items[index], index);
      }
    }),
  );
  return results;
}

async function loadPublicCatalog() {
  try {
    const catRes = await fetchJson(`${apiBase}/api/categories`);
    const categories = Array.isArray(catRes?.categories) ? catRes.categories : [];
    const activeCats = categories.filter(c => c.publishedCount > 0 && categoryById(c.id));
    if (!activeCats.length) throw new Error('No eligible public categories returned');

    const popularPages = await mapConcurrent([1, 2, 3, 4, 5], 5, page =>
      fetchJson(`${apiBase}/api/products?page=${page}&sort=popular`),
    );
    const collectionProducts = popularPages[0];
    const seenCodes = new Set();
    const topProducts = [];
    for (const pageData of popularPages) {
      for (const item of pageData?.products || []) {
        if (!item?.code || seenCodes.has(item.code)) continue;
        seenCodes.add(item.code);
        topProducts.push(item);
        if (topProducts.length >= TOP_PRODUCTS_LIMIT) break;
      }
      if (topProducts.length >= TOP_PRODUCTS_LIMIT) break;
    }
    if (topProducts.length < TOP_PRODUCTS_LIMIT) {
      throw new Error(`Expected ${TOP_PRODUCTS_LIMIT} popular public products, got ${topProducts.length}`);
    }

    const categoryEntries = await mapConcurrent(activeCats, 6, async cat => {
      const data = await fetchJson(
        `${apiBase}/api/products?category=${encodeURIComponent(cat.id)}&page=1&sort=popular`,
      );
      return [cat.id, data];
    });
    return {
      categories,
      collectionProducts,
      topProducts,
      byCategory: Object.fromEntries(categoryEntries),
    };
  } catch (error) {

    throw new Error(`Failed to fetch public catalog for prerender: ${error.message}`);
  }
}

const catalog = await loadPublicCatalog();
const home = await fetchJson(apiBase+'/api/home');
const topicIndex=await fetchJson(apiBase+'/api/topic-index');
const activeCategories = catalog.categories.filter(c => c.publishedCount > 0 && categoryById(c.id));

function relatedForProduct(prod) {
  const catId = (prod.categoryIds || []).find(id => catalog.byCategory[id]);
  const pool = catId ? catalog.byCategory[catId]?.products || [] : catalog.collectionProducts?.products || [];
  return pool.filter(item => item.code !== prod.code).slice(0, 4);
}

const targets = [
  ...Object.entries(publicPages).map(([route]) => ({
    route,
    products: route === 'collection' ? catalog.collectionProducts : null,
    product: null,
    relatedProducts: [],
  })),
  ...activeCategories.map(c => ({
    route: `collection?category=${encodeURIComponent(c.id)}`,
    products: catalog.byCategory[c.id] || null,
    product: null,
    relatedProducts: [],
  })),
  ...GUIDES.map(g => ({
    route: `guide/${g.slug}`,
    products: null,
    product: null,
    relatedProducts: [],
  })),
  ...catalog.topProducts.map(prod => ({
    route: `product/${prod.code}`,
    products: null,
    product: prod,
    relatedProducts: relatedForProduct(prod),
  })),
];

const bundlePath = path.join(root, 'render-rank30.cjs');
const server = existsSync(bundlePath)
  ? null
  : await createServer({
      root,
      server: {middlewareMode: true, hmr: false, watch: null, warmup: {clientFiles: []}},
    });

const sitemapUrls = [];

try {
  const {renderPublicPage} = server
    ? await server.ssrLoadModule('/scripts/render-public-page.jsx')
    : createRequire(import.meta.url)(bundlePath);
  for (const {route, products, product, relatedProducts} of targets) {
    const page = pageMetaFor(route, product);
    const pageUrl = `${publicOrigin}${page.path}`;
    const ogImage = page.ogImage.startsWith('http') ? page.ogImage : `${publicOrigin}${page.ogImage}`;
    const items = Array.isArray(products?.products) ? products.products : [];
    const jsonLdScripts = structuredDataFor(route, {items, product}).map(
      entry => `<script type="application/ld+json">${serializeJsonLd(entry)}</script>`,
    );
    const meta = [
      `<title>${escapeHtml(page.title)}</title>`,
      `<meta name="description" content="${escapeHtml(page.description)}">`,
      `<meta name="robots" content="index,follow">`,
      `<link rel="canonical" href="${escapeHtml(pageUrl)}">`,
      `<meta property="og:type" content="website">`,
      `<meta property="og:site_name" content="PETCIRCLE">`,
      `<meta property="og:locale" content="en_US">`,
      `<meta property="og:title" content="${escapeHtml(page.title)}">`,
      `<meta property="og:description" content="${escapeHtml(page.description)}">`,
      `<meta property="og:url" content="${escapeHtml(pageUrl)}">`,
      `<meta property="og:image" content="${escapeHtml(ogImage)}">`,
      `<meta property="og:image:alt" content="${escapeHtml(page.ogImageAlt)}">`,
      `<meta name="twitter:card" content="summary_large_image">`,
      `<meta name="twitter:title" content="${escapeHtml(page.title)}">`,
      `<meta name="twitter:description" content="${escapeHtml(page.description)}">`,
      `<meta name="twitter:image" content="${escapeHtml(ogImage)}">`,
      ...jsonLdScripts,
    ].join('\n    ');
    const rendered = renderPublicPage(route, {
      topicIndex,categories: catalog.categories,
      sections: route === 'home' ? home.sections : undefined,
      products,
      product,
      relatedProducts,
    });
    const html = template
      .replace(/<title>[^<]*<\/title>/, () => meta)
      .replace(emptyRoot, () => `<div id="root">${rendered}</div>`);
    const directory = path.join(outDir, page.path);
    await mkdir(directory, {recursive: true});
    await writeFile(path.join(directory, 'index.html'), html);
    sitemapUrls.push(pageUrl);
  }
} finally {
  if (server) await server.close();
}

const sitemapXml = [
  '<?xml version="1.0" encoding="UTF-8"?>',
  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ...sitemapUrls.map(url => `  <url>\n    <loc>${escapeHtml(url)}</loc>\n  </url>`),
  '</urlset>',
  '',
].join('\n');

await writeFile(path.join(outDir, 'sitemap.xml'), sitemapXml);
if(!process.argv[2])await writeFile(path.join(root, 'public/sitemap.xml'), sitemapXml);
console.log(`Prerendered ${targets.length} public pages and wrote sitemap.xml (${sitemapUrls.length} URLs)`);
