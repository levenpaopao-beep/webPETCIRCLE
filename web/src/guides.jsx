import React from 'react';
import {ArrowRight, ChatCircleDots, EnvelopeSimple} from '@phosphor-icons/react';
import {GUIDES, guideBySlug} from './guides-data';
import {ContactBand} from './pages';
import {TopicLinks} from './topics';
import {topicSlugs, routeHref} from './public-routes';
import {whatsappHref, emailHref, directContactAttrs} from './direct-contact';
import {YouTubeFacade, videoForGuide} from './youtube-embeds';

export function GuidePage({slug, t, lang, topicIndex}) {
  const guide = guideBySlug(slug) || GUIDES[0];
  const isZh = lang === 'zh';
  const otherGuides = GUIDES.filter(item => item.slug !== guide.slug);
  const video = videoForGuide(guide.slug);
  const ctaIndex = guide.sections.length > 1 ? 1 : 0;
  const guideTitle = isZh ? guide.h1Zh : guide.h1En;
  const guideProduct = {code: guide.slug, displayName: guideTitle};

  return <>
    <article className="page-shell guide-page">
      <nav className="page-breadcrumb" aria-label={t('Breadcrumb')}>
        <a href={routeHref('home')}>{t('Home')}</a>
        <span aria-hidden="true">/</span>
        <span>{t('Wholesale guides')}</span>
        <span aria-hidden="true">/</span>
        <span aria-current="page">{guideTitle}</span>
      </nav>

      <header className="guide-header">
        <span className="eyebrow">{isZh ? guide.eyebrowZh : guide.eyebrowEn}</span>
        <h1>{guideTitle}</h1>
        <p className="guide-intro">{isZh ? guide.introZh : guide.introEn}</p>
        {guide.relatedLinks?.length > 0 && (
          <div className="guide-link-list" aria-label={t('Related collections')}>
            {guide.relatedLinks
              .filter(link => link.href.startsWith('/collection/') || link.href.includes('blank-dog-'))
              .slice(0, 4)
              .map(link => (
                <a key={link.href} className="text-link" href={link.href}>
                  {isZh ? link.labelZh : link.labelEn}
                  <ArrowRight size={16}/>
                </a>
              ))}
          </div>
        )}
      </header>

      <div className="guide-sections">
        {guide.sections.map((section, idx) => (
          <React.Fragment key={idx}>
            <section className="guide-section">
              <h2>{isZh ? section.headingZh : section.headingEn}</h2>
              <p>{isZh ? section.bodyZh : section.bodyEn}</p>
              {section.bulletsEn && (
                <ul className="guide-bullets">
                  {(isZh ? section.bulletsZh : section.bulletsEn).map((item, bIdx) => (
                    <li key={bIdx}>{item}</li>
                  ))}
                </ul>
              )}
              {section.table && (
                <div className="guide-table-wrap">
                  <table className="guide-table">
                    <thead>
                      <tr>
                        {(isZh ? section.table.headersZh : section.table.headersEn).map((h, hIdx) => (
                          <th key={hIdx}>{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {(isZh ? section.table.rowsZh || section.table.rows : section.table.rows).map((row, rIdx) => (
                        <tr key={rIdx}>
                          {row.map((cell, cIdx) => (
                            <td key={cIdx}>{cell}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
            {idx === ctaIndex && (
              <aside className="guide-mid-cta" aria-label={isZh ? '批发询价直连' : 'Wholesale Direct Inquiry'}>
                <div>
                  <span className="eyebrow">{isZh ? '快速批发对接' : 'Direct Factory Inquiry'}</span>
                  <h2>{isZh ? '需要本篇指南对应的批发报价或样衣？' : 'Need wholesale pricing or samples for this guide?'}</h2>
                  <p>
                    {isZh
                      ? '直接联系昆山工厂团队，获取款式清单、尺码表与贴牌起订量报价（支持现有款 100 件起批、500 件贴牌）。'
                      : 'Connect directly with our Kunshan factory team for catalog pricing, size specs, and MOQ options (from 100 pcs/style wholesale or 500 pcs private label).'}
                  </p>
                </div>
                <div className="guide-mid-cta-actions">
                  <a
                    className="btn primary is-whatsapp"
                    href={whatsappHref({lang, product: guideProduct})}
                    {...directContactAttrs('whatsapp', guideProduct, lang)}
                  >
                    <ChatCircleDots size={18} aria-hidden="true" />
                    <span>{isZh ? 'WhatsApp 立即询价' : 'WhatsApp Inquiry'}</span>
                  </a>
                  <a
                    className="btn"
                    href={emailHref({lang, product: guideProduct})}
                    {...directContactAttrs('email', guideProduct, lang)}
                  >
                    <EnvelopeSimple size={18} aria-hidden="true" />
                    <span>{isZh ? '发送邮件咨询' : 'Email Inquiry'}</span>
                  </a>
                </div>
              </aside>
            )}
          </React.Fragment>
        ))}
      </div>

      {video && <YouTubeFacade video={video} lang={lang} />}

      <section className="guide-faq" aria-labelledby="guide-faq-title">
        <h2 id="guide-faq-title">{t('Frequently asked questions')}</h2>
        <div className="guide-faq-list">
          {guide.faqs.map((faq, idx) => (
            <div className="guide-faq-item" key={idx}>
              <h3>{isZh ? faq.qZh : faq.qEn}</h3>
              <p>{isZh ? faq.aZh : faq.aEn}</p>
            </div>
          ))}
        </div>
      </section>

      <aside className="guide-related">
        <div>
          <h2>{t('Related collections')}</h2>
          <div className="guide-link-list">
            <TopicLinks lang={lang} guide={slug} initial={topicIndex}/>
            {guide.relatedLinks.filter(link=>!topicSlugs.includes(link.href.split('/')[2])).map(link => (
              <a key={link.href} className="text-link" href={link.href}>
                {isZh ? link.labelZh : link.labelEn}
                <ArrowRight size={16}/>
              </a>
            ))}
          </div>
        </div>
        <div>
          <h2>{t('More wholesale guides')}</h2>
          <div className="guide-link-list">
            {otherGuides.map(item => (
              <a key={item.slug} className="text-link" href={`/guides/${item.slug}`}>
                {isZh ? item.h1Zh : item.h1En}
                <ArrowRight size={16}/>
              </a>
            ))}
          </div>
        </div>
      </aside>
    </article>
    <ContactBand t={t}/>
  </>;
}
