import {categoryById, categoryBySlug} from './category-seo.js';
import {guideBySlug} from './guides-data.js';
import {videoForGuide, videoObjectJsonLd} from './youtube-data.js';

export const topicSlugs=["blank-dog-clothes", "dog-hoodies-sweatshirts", "valentines-dog-clothes", "dog-wedding-formal-wear", "dog-knitwear-sweaters", "dog-coats-vests", "dog-overalls-jumpsuits", "christmas-dog-clothes", "halloween-dog-costumes"];
export const publicOrigin = 'https://www.petcirclevip.com';

export const publicPages = {
  home: {
    path: '/',
    title: 'PETCIRCLE | Wholesale Pet Apparel & OEM/ODM Manufacturer',
    description: 'PETCIRCLE (Kunshan Jiayuan Garment & Clothing Co., Ltd.) supplies wholesale pet apparel, seasonal dog outfits, knitwear, denim, and private-label OEM/ODM manufacturing.',
    ogImage: '/home/hero-multi-pets-v2.jpg',
    ogImageAlt: 'PETCIRCLE wholesale pet apparel collection lifestyle campaign',
  },
  collection: {
    path: '/collection',
    title: 'Wholesale Pet Apparel Collection | PETCIRCLE',
    description: 'Browse PETCIRCLE wholesale dog clothes, holiday costumes, knitwear, denim, and blank pet apparel. Select styles and sizes to build a B2B quote list.',
    ogImage: '/home/christmas-pets-v2.jpg',
    ogImageAlt: 'PETCIRCLE wholesale dog apparel and holiday collections',
  },
  about: {
    path: '/about',
    title: 'About PETCIRCLE | China Pet Apparel Manufacturer Since Early 2000s',
    description: 'Meet PETCIRCLE by Kunshan Jiayuan Garment & Clothing Co., Ltd. — an experienced China pet apparel manufacturer integrating design, sampling, production, and warehousing.',
    ogImage: '/home/hero-multi-pets-v2.jpg',
    ogImageAlt: 'About PETCIRCLE pet apparel design and manufacturing',
  },
  oem: {
    path: '/oem-odm',
    title: 'Pet Apparel OEM, ODM & OBM Factory (500 MOQ) | PETCIRCLE',
    description: 'Custom pet apparel OEM, ODM & OBM manufacturer in China. Private label existing styles from 500 pcs MOQ or custom pet t-shirts & hoodies from 2,000 pcs.',
    ogImage: '/oem/hero-leven-linen-approved-v1.png',
    ogImageAlt: 'PETCIRCLE custom pet apparel OEM and ODM sampling consultation',
  },
};

const PRODUCT_PATH_RE = /^\/product\/([A-Za-z0-9_-]+)$/;

export function routeFor(location = globalThis.location) {
  const fragment = location?.hash?.replace(/^#\/?/, '');
  if (fragment) return fragment;
  const path = location?.pathname?.replace(/\/$/, '') || '/';
  if (path.startsWith('/collection/')) {
    const slug = path.slice('/collection/'.length);
    const cat = categoryBySlug(slug);
    if (cat) {
      const params = new URLSearchParams(location?.search || '');
      params.delete('category');
      const next = new URLSearchParams({category: cat.id});
      for (const [k, v] of params.entries()) next.append(k, v);
      return 'collection?' + next.toString();
    }
  }
  if (path.startsWith('/topics/')) {
    const slug = path.slice('/topics/'.length);
    if (topicSlugs.includes(slug.split('/')[0])) return 'topic/' + slug;
  }
  if (path.startsWith('/guides/')) {
    const slug = path.slice('/guides/'.length);
    const guide = guideBySlug(slug);
    if (guide) return `guide/${guide.slug}`;
  }
  const prodMatch = path.match(PRODUCT_PATH_RE);
  if (prodMatch) return `product/${prodMatch[1]}`;
  const route = Object.keys(publicPages).find(name => publicPages[name].path === path);
  return route ? route + (location?.search || '') : 'home';
}

export function routeHref(route) {
  const raw = String(route || '');
  const [name, search = ''] = raw.split('?');
  if(name.startsWith('topic/'))return '/topics/'+name.slice(6);
  if (name.startsWith('guide/')) {
    const slug = name.slice('guide/'.length);
    if (guideBySlug(slug)) return `/guides/${slug}${search ? '?' + search : ''}`;
  }
  if (name.startsWith('product/')) {
    const code = name.slice('product/'.length);
    if (/^[A-Za-z0-9_-]+$/.test(code)) return `/product/${code}${search ? '?' + search : ''}`;
  }
  if (name === 'collection' && search) {
    const params = new URLSearchParams(search);
    const keys = [...params.keys()];
    if (keys.length === 1 && keys[0] === 'category') {
      const cat = categoryById(params.get('category'));
      if (cat) return `/collection/${cat.slug}`;
    }
  }
  return Object.hasOwn(publicPages, name)
    ? publicPages[name].path + raw.slice(name.length)
    : '/#/' + raw;
}

export function isPublicPath(pathname = '/') {
  const path = String(pathname || '/').replace(/\/$/, '') || '/';
  if (Object.values(publicPages).some(page => page.path === path)) return true;
  if (path.startsWith('/collection/')) {
    return Boolean(categoryBySlug(path.slice('/collection/'.length)));
  }
  if (path.startsWith('/topics/')) {
    const parts = path.split('/');
    return topicSlugs.includes(parts[2]) && (parts.length === 3 || (parts.length === 5 && parts[3] === 'page' && /^[1-9][0-9]{0,2}$/.test(parts[4])));
  }
  if (path.startsWith('/guides/')) {
    return Boolean(guideBySlug(path.slice('/guides/'.length)));
  }
  return PRODUCT_PATH_RE.test(path);
}

function resolveProductNameEn(prod, code) {
  const candidate = prod?.translations?.name?.en || prod?.nameEn || prod?.translations?.name?.zh || prod?.nameZh || '';
  return String(candidate).trim() || code;
}

export function pageMetaFor(route = 'home', productData = null) {
  const raw = String(route || 'home');
  const [name, search = ''] = raw.split('?');
  if (name.startsWith('guide/')) {
    const guide = guideBySlug(name.slice('guide/'.length));
    if (guide) {
      return {
        path: `/guides/${guide.slug}`,
        title: guide.title,
        description: guide.description,
        ogImage: guide.ogImage,
        ogImageAlt: `${guide.h1En} — PETCIRCLE`,
        guide,
      };
    }
  }
  if (name.startsWith('product/')) {
    const code = name.slice('product/'.length);
    const prod = productData && productData.code === code ? productData : null;
    const prodName = resolveProductNameEn(prod, code);
    const isCodeOnly = prodName.toLowerCase() === String(code).toLowerCase();
    const rawDesc = (prod?.descriptionEn || '').replace(/\s+/g, ' ').trim();
    const description = rawDesc
      ? rawDesc.slice(0, 155)
      : isCodeOnly
        ? `Wholesale pet apparel style ${code} from PETCIRCLE pet apparel manufacturer. View sizing, base wholesale pricing, and add to your B2B quote list.`
        : `Wholesale ${prodName} (${code}) from PETCIRCLE pet apparel manufacturer. View sizing, base wholesale pricing, and add to your B2B quote list.`;
    const ogImage = prod?.image || '/home/hero-multi-pets-v2.jpg';
    return {
      path: `/product/${code}`,
      title: isCodeOnly ? `${code} Wholesale Pet Apparel | PETCIRCLE` : `${prodName} (${code}) Wholesale | PETCIRCLE`,
      description,
      ogImage,
      ogImageAlt: `${prodName} — PETCIRCLE wholesale pet apparel`,
      productCode: code,
      product: prod,
    };
  }
  if (name === 'collection' && search) {
    const params = new URLSearchParams(search);
    const catId = params.get('category');
    const hasExtra = params.get('series') || params.get('search');
    if (catId && !hasExtra) {
      const cat = categoryById(catId);
      if (cat) {
        return {
          path: `/collection/${cat.slug}`,
          title: cat.title,
          description: cat.description,
          ogImage: cat.ogImage,
          ogImageAlt: `${cat.en} — PETCIRCLE wholesale pet apparel`,
          category: cat,
        };
      }
    }
  }
  return Object.hasOwn(publicPages, name) ? publicPages[name] : publicPages.home;
}

function breadcrumbList(items) {
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: items.map(([name, url], index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name,
      item: url,
    })),
  };
}

function itemListSchema(items, pageUrl, listName) {
  const slice = items.slice(0, 24);
  return {
    '@context': 'https://schema.org',
    '@type': 'ItemList',
    '@id': `${pageUrl}#itemlist`,
    name: listName,
    url: pageUrl,
    numberOfItems: slice.length,
    itemListElement: slice.map((item, index) => {
      const image = item?.image
        ? (String(item.image).startsWith('http') ? item.image : `${publicOrigin}${item.image}`)
        : null;
      const itemUrl = item?.code
        ? `${publicOrigin}/product/${encodeURIComponent(item.code)}`
        : pageUrl;
      return {
        '@type': 'ListItem',
        position: index + 1,
        name: resolveProductNameEn(item, item?.code || `Style ${index + 1}`),
        url: itemUrl,
        ...(image ? {image} : {}),
      };
    }),
  };
}

export function structuredDataFor(route = 'home', context = []) {
  const items = Array.isArray(context) ? context : context?.items || [];
  const productData = Array.isArray(context) ? null : context?.product || null;
  const meta = pageMetaFor(route, productData);
  const key = String(route || 'home').split('?')[0];
  const resolvedKey = Object.hasOwn(publicPages, key) ? key : 'home';
  const orgId = `${publicOrigin}/#organization`;
  const siteId = `${publicOrigin}/#website`;
  const pageUrl = `${publicOrigin}${meta.path}`;

  const organization = {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    '@id': orgId,
    name: 'PETCIRCLE',
    legalName: 'Kunshan Jiayuan Garment & Clothing Co., Ltd.',
    url: `${publicOrigin}/`,
    logo: `${publicOrigin}/brand/petcircle-header-original-v1.svg`,
    description: 'B2B wholesale pet apparel supplier and custom OEM/ODM pet clothing manufacturer based in Kunshan, Jiangsu, China.',
    email: 'levenwong@foxmail.com',
    telephone: '+86-130-0324-6055',
    areaServed: 'Worldwide',
    knowsAbout: [
      'Wholesale Pet Apparel',
      'Private Label Dog Clothes',
      'OEM/ODM Pet Clothing Manufacturing',
      'Blank Dog Clothes Wholesale',
      'Pet Knitwear Manufacturing',
      'Embroidery and Custom Pet Apparel',
      'Porch Goose Outfits Wholesale',
    ],
    sameAs: [
      'https://www.youtube.com/@PETCIRCLE-889',
      'https://www.pinterest.com/wangleven6005/',
    ],
    address: {
      '@type': 'PostalAddress',
      addressLocality: 'Kunshan',
      addressRegion: 'Jiangsu',
      addressCountry: 'CN',
    },
    contactPoint: {
      '@type': 'ContactPoint',
      contactType: 'sales',
      email: 'levenwong@foxmail.com',
      telephone: '+86-130-0324-6055',
      availableLanguage: ['English', 'Chinese'],
    },
  };

  if (meta.guide) {
    const g = meta.guide;
    const guideVideo = videoForGuide(g.slug);
    const guideVideoLd = guideVideo ? [videoObjectJsonLd(guideVideo, pageUrl)] : [];
    return [
      organization,
      {
        '@context': 'https://schema.org',
        '@type': 'Article',
        headline: g.h1En,
        description: g.description,
        dateModified: g.dateModified,
        inLanguage: 'en',
        mainEntityOfPage: pageUrl,
        image: `${publicOrigin}${g.ogImage}`,
        author: {'@id': orgId},
        publisher: {'@id': orgId},
      },
      {
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        mainEntity: g.faqs.map(faq => ({
          '@type': 'Question',
          name: faq.qEn,
          acceptedAnswer: {
            '@type': 'Answer',
            text: faq.aEn,
          },
        })),
      },
      ...guideVideoLd,
      breadcrumbList([
        ['Home', `${publicOrigin}/`],
        ['Wholesale Guides', `${publicOrigin}/guides/${g.slug}`],
      ]),
    ];
  }

  if (meta.productCode) {
    const p = meta.product;
    const prodName = resolveProductNameEn(p, meta.productCode);
    const images = (p?.images?.length ? p.images : [p?.image].filter(Boolean)).map(src =>
      String(src).startsWith('http') ? src : `${publicOrigin}${src}`,
    );
    const prices = (p?.variants || []).map(v => v.price).filter(v => typeof v === 'number' && Number.isFinite(v));
    const lowPrice = prices.length ? Math.min(...prices) : null;
    const highPrice = prices.length ? Math.max(...prices) : null;
    const primaryCatId = (p?.categoryIds || []).find(id => categoryById(id));
    const primaryCat = primaryCatId ? categoryById(primaryCatId) : null;
    const sizes = [...new Set((p?.variants || []).map(v => v.size).filter(Boolean))];
    const colors = [...new Set((p?.variants || []).map(v => v.colorEn || v.color).filter(Boolean))];
    const crumbs = [
      ['Home', `${publicOrigin}/`],
      ['Collection', `${publicOrigin}/collection`],
      ...(primaryCat ? [[primaryCat.en, `${publicOrigin}/collection/${primaryCat.slug}`]] : []),
      [prodName, pageUrl],
    ];
    return [
      organization,
      {
        '@context': 'https://schema.org',
        '@type': 'Product',
        name: prodName,
        sku: meta.productCode,
        mpn: meta.productCode,
        description: meta.description,
        url: pageUrl,
        ...(primaryCat ? {category: primaryCat.en} : {}),
        ...(colors.length ? {color: colors.join(', ')} : {}),
        ...(sizes.length ? {size: sizes.join(', ')} : {}),
        ...(images.length ? {image: images} : {}),
        brand: {'@type': 'Brand', name: 'PETCIRCLE'},
        manufacturer: {'@id': orgId},
        ...(lowPrice !== null ? {
          offers: {
            '@type': 'AggregateOffer',
            priceCurrency: p?.currency || 'USD',
            lowPrice: lowPrice.toFixed(2),
            highPrice: highPrice.toFixed(2),
            offerCount: p?.variants?.length || 1,
            url: pageUrl,
          },
        } : {}),
      },
      breadcrumbList(crumbs),
    ];
  }

  if (meta.category) {
    const hasItems = Array.isArray(items) && items.length > 0;
    const out = [
      organization,
      {
        '@context': 'https://schema.org',
        '@type': 'CollectionPage',
        '@id': `${pageUrl}#webpage`,
        url: pageUrl,
        name: meta.title,
        description: meta.description,
        inLanguage: 'en',
        isPartOf: {'@id': siteId},
        about: {'@id': orgId},
        ...(hasItems ? {mainEntity: {'@id': `${pageUrl}#itemlist`}} : {}),
      },
      breadcrumbList([
        ['Home', `${publicOrigin}/`],
        ['Collection', `${publicOrigin}/collection`],
        [meta.category.en, pageUrl],
      ]),
    ];
    if (hasItems) {
      out.push(itemListSchema(items, pageUrl, `${meta.category.en} — PETCIRCLE`));
    }
    return out;
  }

  if (resolvedKey === 'home') {
    return [
      organization,
      {
        '@context': 'https://schema.org',
        '@type': 'WebSite',
        '@id': siteId,
        name: 'PETCIRCLE',
        url: `${publicOrigin}/`,
        inLanguage: ['en', 'zh-CN'],
        publisher: {'@id': orgId},
      },
    ];
  }

  if (resolvedKey === 'collection') {
    const hasItems = Array.isArray(items) && items.length > 0;
    const out = [
      organization,
      {
        '@context': 'https://schema.org',
        '@type': 'CollectionPage',
        '@id': `${pageUrl}#webpage`,
        url: pageUrl,
        name: meta.title,
        description: meta.description,
        inLanguage: 'en',
        isPartOf: {'@id': siteId},
        about: {'@id': orgId},
        ...(hasItems ? {mainEntity: {'@id': `${pageUrl}#itemlist`}} : {}),
      },
      breadcrumbList([
        ['Home', `${publicOrigin}/`],
        ['Collection', pageUrl],
      ]),
    ];
    if (hasItems) {
      out.push(itemListSchema(items, pageUrl, 'Wholesale Pet Apparel Collection — PETCIRCLE'));
    }
    return out;
  }

  if (resolvedKey === 'about') {
    return [
      organization,
      {
        '@context': 'https://schema.org',
        '@type': 'AboutPage',
        '@id': `${pageUrl}#webpage`,
        url: pageUrl,
        name: meta.title,
        description: meta.description,
        inLanguage: 'en',
        isPartOf: {'@id': siteId},
        mainEntity: {'@id': orgId},
      },
      breadcrumbList([
        ['Home', `${publicOrigin}/`],
        ['About', pageUrl],
      ]),
    ];
  }

  return [
    organization,
    {
      '@context': 'https://schema.org',
      '@type': 'WebPage',
      '@id': `${pageUrl}#webpage`,
      url: pageUrl,
      name: meta.title,
      description: meta.description,
      inLanguage: 'en',
      isPartOf: {'@id': siteId},
      about: {'@id': orgId},
    },
    {
      '@context': 'https://schema.org',
      '@type': 'Service',
      name: 'Custom Pet Apparel OEM / ODM & Private Label Manufacturing',
      serviceType: 'Pet Apparel OEM / ODM Manufacturing',
      provider: {'@id': orgId},
      url: pageUrl,
      areaServed: 'Worldwide',
      hasOfferCatalog: {
        '@type': 'OfferCatalog',
        name: 'PETCIRCLE OEM / ODM Services',
        itemListElement: [
          {
            '@type': 'Offer',
            itemOffered: {
              '@type': 'Service',
              name: 'Existing Style Private Label',
              description: 'Start with an existing PETCIRCLE style and add custom neck labels, hangtags, and packaging. From 500 pieces per style, up to 5 sizes.',
            },
          },
          {
            '@type': 'Offer',
            itemOffered: {
              '@type': 'Service',
              name: 'Custom Design Sampling',
              description: 'Develop new pet clothing styles from a sketch, mood board, or fit brief through sampling and bulk production. From 2,000 pieces per style, up to 5 sizes.',
            },
          },
          {
            '@type': 'Offer',
            itemOffered: {
              '@type': 'Service',
              name: 'Quotation from Your Sample',
              description: 'Assess materials, construction, and workmanship from a physical sample to provide a clear product brief quotation.',
            },
          },
          {
            '@type': 'Offer',
            itemOffered: {
              '@type': 'Service',
              name: 'Collection Development',
              description: 'Develop coordinated everyday and seasonal pet apparel collections tailored to target market, sales channel, and launch plan.',
            },
          },
        ],
      },
    },
    breadcrumbList([
      ['Home', `${publicOrigin}/`],
      ['OEM / ODM', pageUrl],
    ]),
  ];
}
