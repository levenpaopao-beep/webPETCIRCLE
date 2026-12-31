import { renderPublicPage } from './render-public-page.jsx';
import { publicOrigin } from '../src/public-routes.js';
import { videoForTopic, videoObjectJsonLd } from '../src/youtube-data.js';
import { readFileSync } from 'node:fs';
const shell = readFileSync('web/shell.html', 'utf8');
const escape = (s) => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;');
function render(data) {
  const { slug, number: n, products, h1, heroImages, desc } = data;
  const path = slug + (n === 1 ? '' : '/page/' + n);
  const url = publicOrigin + '/collection/' + path;
  const title = data.title + (n === 1 ? '' : ' · Page ' + n);
  const image = publicOrigin + heroImages[0].image;
  const list = {
    '@context': 'https://schema.org',
    '@type': 'ItemList',
    itemListElement: products.map((p, i) => ({
      '@type': 'ListItem',
      position: (n - 1) * 24 + i + 1,
      name: p.nameEn,
      url: publicOrigin + '/product/' + encodeURIComponent(p.code),
      image: publicOrigin + p.image,
    })),
  };
  const crumbs = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      ['Home', '/'],
      ['Collection', '/collection'],
      [h1, '/collection/' + slug],
    ].map(([name, href], i) => ({ '@type': 'ListItem', position: i + 1, name, item: publicOrigin + href })),
  };
  const collectionPage = {
    '@context': 'https://schema.org',
    '@type': 'CollectionPage',
    name: title,
    description: desc,
    url,
  };
  const faqPage =
    n === 1 && Array.isArray(data.faq) && data.faq.length
      ? {
          '@context': 'https://schema.org',
          '@type': 'FAQPage',
          mainEntity: data.faq.map(([q, a]) => ({
            '@type': 'Question',
            name: q,
            acceptedAnswer: { '@type': 'Answer', text: a },
          })),
        }
      : null;
  const meta =
    '<title>' +
    escape(title) +
    '</title><meta name="robots" content="index,follow"><link rel="canonical" href="' +
    url +
    '">' +
    Object.entries({
      description: desc,
      'og:title': title,
      'og:url': url,
      'og:type': 'website',
      'og:image': image,
      'og:image:alt': heroImages[0].nameEn,
      'og:description': desc,
      'twitter:title': title,
      'twitter:image': image,
      'twitter:description': desc,
      'twitter:card': 'summary_large_image',
    })
      .map(
        ([k, v]) =>
          '<meta ' +
          (k.startsWith('og:') ? 'property' : 'name') +
          '="' +
          k +
          '" content="' +
          escape(v) +
          '">',
      )
      .join('') +
    '<script type="application/ld+json">' +
    JSON.stringify([
      collectionPage,
      list,
      crumbs,
      ...(faqPage ? [faqPage] : []),
      ...(videoForTopic(slug) ? [videoObjectJsonLd(videoForTopic(slug), url)] : []),
    ]).replaceAll('<', '\\u003c') +
    '</script>';
  const body = renderPublicPage('topic/' + path, { products: data });
  return shell
    .replace(/<title>.*?<\/title>/, () => meta)
    .replace('<div id="root"></div>', () => '<div id="root">' + body + '</div>');
}
process.stdout.write(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(render)));
