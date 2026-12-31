import {pname} from './lib';

export const WHATSAPP_NUMBER = '85284831068';
export const WHATSAPP_DISPLAY = '+852 8483 1068';
export const CONTACT_EMAIL = 'levenwong@foxmail.com';

const GENERAL_WHATSAPP = {
  en: 'Hi PETCIRCLE, I’m interested in your pet apparel.',
  zh: '您好 PETCIRCLE，我对你们的宠物服装感兴趣。',
  ru: 'Здравствуйте, PETCIRCLE! Меня интересует ваша одежда для питомцев.',
  es: 'Hola PETCIRCLE, me interesa su ropa para mascotas.'
};

const PRODUCT_WHATSAPP = {
  en: (code, name) => `Hi PETCIRCLE, I’m interested in item ${code}${name ? ` (${name})` : ''}.`,
  zh: (code, name) => `您好 PETCIRCLE，我想咨询款号 ${code}${name ? `（${name}）` : ''}。`,
  ru: (code, name) => `Здравствуйте, PETCIRCLE! Меня интересует модель ${code}${name ? ` (${name})` : ''}.`,
  es: (code, name) => `Hola PETCIRCLE, me interesa el artículo ${code}${name ? ` (${name})` : ''}.`
};

const GENERAL_EMAIL = {
  en: {
    subject: 'Inquiry - PETCIRCLE Pet Apparel',
    body: 'Hi PETCIRCLE,\n\nI’m interested in your pet apparel.'
  },
  zh: {
    subject: '宠物服装咨询 - PETCIRCLE',
    body: '您好 PETCIRCLE：\n\n我对你们的宠物服装感兴趣。'
  },
  ru: {
    subject: 'Запрос - PETCIRCLE',
    body: 'Здравствуйте, PETCIRCLE!\n\nМеня интересует ваша одежда для питомцев.'
  },
  es: {
    subject: 'Consulta - PETCIRCLE',
    body: 'Hola PETCIRCLE:\n\nMe interesa su ropa para mascotas.'
  }
};

const PRODUCT_EMAIL = {
  en: (code, name) => ({
    subject: `Inquiry: ${code}${name ? ` - ${name}` : ''}`,
    body: `Hi PETCIRCLE,\n\nI’m interested in item ${code}${name ? ` (${name})` : ''}.`
  }),
  zh: (code, name) => ({
    subject: `产品咨询：${code}${name ? ` - ${name}` : ''}`,
    body: `您好 PETCIRCLE：\n\n我想咨询款号 ${code}${name ? `（${name}）` : ''}。`
  }),
  ru: (code, name) => ({
    subject: `Запрос по модели: ${code}${name ? ` - ${name}` : ''}`,
    body: `Здравствуйте, PETCIRCLE!\n\nМеня интересует модель ${code}${name ? ` (${name})` : ''}.`
  }),
  es: (code, name) => ({
    subject: `Consulta: ${code}${name ? ` - ${name}` : ''}`,
    body: `Hola PETCIRCLE:\n\nMe interesa el artículo ${code}${name ? ` (${name})` : ''}.`
  })
};

function resolveLang(lang) {
  return GENERAL_WHATSAPP[lang] ? lang : 'en';
}

function resolveProductName(product, lang) {
  if (!product) return '';
  if (product.displayName) return product.displayName;
  return pname(product, lang);
}

export function whatsappMessage({lang = 'en', product = null} = {}) {
  const code = resolveLang(lang);
  return product?.code
    ? PRODUCT_WHATSAPP[code](product.code, resolveProductName(product, code))
    : GENERAL_WHATSAPP[code];
}

export function whatsappHref({lang = 'en', product = null} = {}) {
  return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(whatsappMessage({lang, product}))}`;
}

export function whatsappTextHref(text) {
  return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(text || GENERAL_WHATSAPP.en)}`;
}

export function buildQuoteListText({cart = [], products = {}, lang = 'en'} = {}) {
  const isZh = resolveLang(lang) === 'zh';
  const grouped = new Map();
  let total = 0;
  for (const line of cart) {
    const qty = Number(line.quantity) || 0;
    if (qty <= 0) continue;
    total += qty;
    const p = products[line.code];
    const v = p?.variants?.find(item => item.sku === line.sku);
    const label = v ? `${isZh ? (v.color || v.colorEn || '') : (v.colorEn || v.color || '')}/${v.size || ''}`.replace(/^\/|\/$/g, '') : line.sku;
    const entry = grouped.get(line.code) || {name: p ? resolveProductName(p, lang) : '', items: []};
    entry.items.push(`${label} × ${qty}`);
    grouped.set(line.code, entry);
  }
  const lines = [];
  for (const [code, info] of grouped.entries()) {
    lines.push(`- ${code}${info.name ? ` (${info.name})` : ''}: ${info.items.join(', ')}`);
  }
  if (!lines.length) return whatsappMessage({lang});
  return isZh
    ? `您好 PETCIRCLE，我想咨询以下选品清单的批发报价：\n${lines.join('\n')}\n合计：${total} 件`
    : `Hi PETCIRCLE, I’d like a wholesale quote for these selected styles:\n${lines.join('\n')}\nTotal: ${total} pcs`;
}

export function emailDraft({lang = 'en', product = null} = {}) {
  const code = resolveLang(lang);
  return product?.code
    ? PRODUCT_EMAIL[code](product.code, resolveProductName(product, code))
    : GENERAL_EMAIL[code];
}

export function emailHref({lang = 'en', product = null} = {}) {
  const draft = emailDraft({lang, product});
  return `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(draft.subject)}&body=${encodeURIComponent(draft.body)}`;
}

export function gmailComposeHref({lang = 'en', product = null} = {}) {
  const draft = emailDraft({lang, product});
  return `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(CONTACT_EMAIL)}&su=${encodeURIComponent(draft.subject)}&body=${encodeURIComponent(draft.body)}`;
}

export function directContactAttrs(kind, product = null, lang = 'en') {
  const attrs = {'data-direct-contact': kind};
  if (product?.code) {
    attrs['data-product-code'] = product.code;
    const name = resolveProductName(product, resolveLang(lang));
    if (name) attrs['data-product-name'] = name;
  }
  return attrs;
}

export function isMobileDevice() {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') return false;
  const uaMobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || '');
  const narrowTouch = typeof window.matchMedia === 'function'
    && window.matchMedia('(max-width: 760px)').matches
    && (navigator.maxTouchPoints || 0) > 0;
  return uaMobile || narrowTouch;
}
