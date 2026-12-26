import React, { useEffect, useState } from 'react';
import { api } from './lib';
import { ProductCard } from './pages';
import { guideBySlug } from './guides-data';
import { whatsappHref, directContactAttrs } from './direct-contact';
import { publicOrigin } from './public-routes';
import { YouTubeFacade, videoForTopic } from './youtube-embeds';

export function TopicLinks({ lang, guide, initial }) {
  const [index, set] = useState(initial || {});
  useEffect(() => {
    api('/topic-index')
      .then(set)
      .catch(() => {});
  }, []);
  return (
    <div className="topic-links">
      {Object.entries(index)
        .filter(([, d]) => !guide || d.guides.includes(guide))
        .map(([slug, d]) => (
          <a key={slug} className="text-link" href={'/collection/' + slug}>
            {lang === 'zh' ? d.h1Zh : d.h1}
          </a>
        ))}
    </div>
  );
}
const labels = {
  en: [
    'Home',
    'Collection',
    'Wholesale Pet Apparel',
    'Browse Styles',
    'Discuss Your Project',
    'Featured Styles',
    'All Styles',
    'Planning Your Own Collection?',
    'Share the style number, artwork, target quantity and destination country. We’ll review the details with you before discussing samples.',
    'Wholesale Questions',
    'Related Guides',
    'View All Styles',
    'Page',
    'This collection is unavailable.',
    'Loading…',
    'Blank Dog Clothes',
    'Private Label',
  ],
  zh: [
    '首页',
    '现货产品',
    '宠物服装批发',
    '浏览款式',
    '洽谈定制',
    '精选款式',
    '全部款式',
    '计划定制自己的系列？',
    '请提供款号、图案、目标数量和目的地。我们会与您核对细节，再讨论打样。',
    '批发常见问题',
    '相关指南',
    '查看全部款式',
    '页',
    '专题暂不可用。',
    '正在加载…',
    '空白宠物服装',
    '贴牌定制',
  ],
};
export function track(slug, kind) {
  try {
    const token = sessionStorage.topicVisit || (sessionStorage.topicVisit = crypto.randomUUID());
    api('/topic-event?slug=' + slug, { kind, token }).catch(() => {});
  } catch {}
}
export function Topic(props) {
  const { route, user, lang, initial, preview } = props;
  const [, slug, , n = '1'] = route.split('/');
  const [data, set] = useState(initial);
  const zh = lang === 'zh',
    l = labels[zh ? 'zh' : 'en'];
  useEffect(() => {
    if (preview) return;
    let active = true;
    const load = () =>
      api('/topics?slug=' + slug + '&page=' + n)
        .then((d) => {
          if (active) set(d);
        })
        .catch(() => {
          if (active) set(false);
        });
    load();
    window.addEventListener('focus', load);
    return () => {
      active = false;
      window.removeEventListener('focus', load);
    };
  }, [route, user?.id, user?.currency, preview]);
  useEffect(() => {
    if (!data || preview) return;
    track(slug, 'view');
    const url = publicOrigin + '/collection/' + route.slice(6);
    document.title = (zh ? data.titleZh : data.title) + (n === '1' ? '' : ' · ' + l[12] + ' ' + n);
    const canonical = document.querySelector('link[rel=canonical]');
    if (canonical) canonical.href = url;
    for (const [key, v] of Object.entries({
      description: zh ? data.descZh : data.desc,
      'og:title': document.title,
      'og:url': url,
      'og:image': publicOrigin + data.heroImages[0].image,
      'og:description': zh ? data.descZh : data.desc,
    })) {
      const el = document.querySelector('meta[name="' + key + '"],meta[property="' + key + '"]');
      if (el) el.content = v;
    }
  }, [data, lang, preview]);
  if (!data) return <div className="page-shell">{data === false ? l[13] : l[14]}</div>;
  const heading = zh ? data.h1Zh : data.h1;
  const url = '/collection/' + slug;
  const scroll = () => document.getElementById('topic-all')?.scrollIntoView({ block: 'start' });
  const cards = (items) => (
    <div className="product-grid topic-grid">
      {items.map((p) => (
        <ProductCard key={p.code} {...props} p={p} open={() => props.setProduct(p)} />
      ))}
    </div>
  );
  const discuss = (
    <a className="text-link" href={whatsappHref({ lang })} {...directContactAttrs('whatsapp', null, lang)}>
      {l[4]}
    </a>
  );
  const topicVideo = videoForTopic(slug);
  const sizes = [...new Set(data.featured.flatMap((p) => p.variants.map((v) => v.size)))];
  return (
    <div className="topic">
      <nav className="section page-breadcrumb">
        <a href="/">{l[0]}</a> / <a href="/collection">{l[1]}</a> /{' '}
        {slug === 'blank-dog-clothes' ? l[15] : heading}
      </nav>
      <div className="topic-banner">
        <div className="section topic-split">
          <div>
            <span className="eyebrow">{l[2]}</span>
            <h1>{heading}</h1>
            <p>{zh ? data.bodyZh : data.body}</p>
            <div className="topic-actions">
              <button className="btn" onClick={scroll}>
                {l[3]}
              </button>
              {discuss}
            </div>
          </div>
          <div className="topic-photos">
            {data.heroImages.map((p) => (
              <img key={p.image} src={p.image} alt={zh ? p.nameZh : p.nameEn} />
            ))}
          </div>
        </div>
      </div>
      {!!data.featured.length && (
        <section className="section">
          <div className="topic-actions">
            <h2>{l[5]}</h2>
            <small>
              {data.products[0].currency} / {sizes.join(' · ')}
            </small>
          </div>
          {cards(data.featured)}
          <button className="text-link topic-all" onClick={scroll}>
            {l[11]}
          </button>
        </section>
      )}
      <section className="section" id="topic-all">
        <h2>
          {l[6]} ({data.total})
        </h2>
        {cards(data.products)}
        <nav className="topic-pages" aria-label={l[12]}>
          {Array.from({ length: data.pages }, (_, i) => (
            <a
              key={i}
              aria-current={i + 1 === data.number ? 'page' : undefined}
              href={url + (i ? '/page/' + (i + 1) : '')}
            >
              {i + 1}
            </a>
          ))}
        </nav>
      </section>
      {topicVideo && (
        <section className="section">
          <YouTubeFacade video={topicVideo} lang={lang} />
        </section>
      )}
      <div className="topic-custom">
        <div className="section topic-actions">
          <div>
            <span className="eyebrow">
              {l[16]}
              {' / OEM & ODM'}
            </span>
            <h2>{l[7]}</h2>
            <p>{l[8]}</p>
          </div>
          {discuss}
        </div>
      </div>
      <section className="section">
        <h2>{l[9]}</h2>
        {data.faq.map(([q, a, z, b], i) => (
          <div className="topic-row" key={i}>
            <h3>{zh ? z : q}</h3>
            <div>{zh ? b : a}</div>
          </div>
        ))}
        <div className="topic-row">
          <h3>{l[10]}</h3>
          <div className="topic-actions">
            {data.guides.map((k) => (
              <a key={k} href={'/guides/' + k}>
                {guideBySlug(k)[zh ? 'h1Zh' : 'h1En']}
              </a>
            ))}
            {slug === 'dog-hoodies-sweatshirts' && <a href="/collection/blank-dog-clothes">{l[15]}</a>}
          </div>
        </div>
      </section>
    </div>
  );
}
