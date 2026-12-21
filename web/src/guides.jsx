import React from 'react';
import {ArrowRight} from '@phosphor-icons/react';
import {GUIDES, guideBySlug} from './guides-data';
import {ContactBand} from './pages';
import {TopicLinks} from './topics';
import {topicSlugs,routeHref} from './public-routes';

export function GuidePage({slug, t, lang,topicIndex}) {
  const guide = guideBySlug(slug) || GUIDES[0];
  const isZh = lang === 'zh';
  const otherGuides = GUIDES.filter(item => item.slug !== guide.slug);

  return <>
    <article className="page-shell guide-page">
      <nav className="page-breadcrumb" aria-label={t('Breadcrumb')}>
        <a href={routeHref('home')}>{t('Home')}</a>
        <span aria-hidden="true">/</span>
        <span>{t('Wholesale guides')}</span>
        <span aria-hidden="true">/</span>
        <span aria-current="page">{isZh ? guide.h1Zh : guide.h1En}</span>
      </nav>

      <header className="guide-header">
        <span className="eyebrow">{isZh ? guide.eyebrowZh : guide.eyebrowEn}</span>
        <h1>{isZh ? guide.h1Zh : guide.h1En}</h1>
        <p className="guide-intro">{isZh ? guide.introZh : guide.introEn}</p>
      </header>

      <div className="guide-sections">
        {guide.sections.map((section, idx) => (
          <section className="guide-section" key={idx}>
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
        ))}
      </div>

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
