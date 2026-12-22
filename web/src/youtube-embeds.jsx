import React, {useState} from 'react';
import {ArrowSquareOut, Play} from '@phosphor-icons/react';

const VIDEO_MAP = {
  blanks: {
    id: '1LhScZsRjsc',
    titleEn: 'Blank Dog Hoodies & Custom Pet Apparel Studio | PETCIRCLE Wholesale',
    titleZh: '空白宠物卫衣与定制工作室实拍 | PETCIRCLE 批发',
    captionEn: 'Factory walkthrough of blank dog hoodies, cotton fleece surfaces, and decoration-ready back panels.',
    captionZh: '展示空白宠物卫衣、棉质抓绒面料及无接缝印花后背细节。',
    isShort: true,
  },
  goose: {
    id: 'AYS--fb5TVQ',
    titleEn: 'Wholesale Porch Goose Outfits & Dog Wedding Formal Wear | PETCIRCLE',
    titleZh: '门廊鹅服装与宠物礼服批发实拍 | PETCIRCLE',
    captionEn: 'Seasonal porch goose outfits and formal boutique pet apparel crafted in our Kunshan factory.',
    captionZh: '昆山工厂实拍门廊鹅季节装与精品宠物礼服系列。',
    isShort: true,
  },
  wedding: {
    id: 'sfDL9BeEqZQ',
    titleEn: 'Boutique Dog Wedding Dresses Wholesale | PETCIRCLE',
    titleZh: '宠物婚纱礼服批发实拍 | PETCIRCLE',
    captionEn: 'Lace, tulle, and tailored formal pet dresses built for boutique bridal and occasion assortments.',
    captionZh: '面向海外精品店婚礼与礼服系列的蕾丝、网纱宠物礼服实拍。',
    isShort: true,
  },
  knitwear: {
    id: 'HSD83n34JRo',
    titleEn: 'Boutique Dog Denim Jackets & Knitted Sweaters | PETCIRCLE Wholesale',
    titleZh: '宠物牛仔外套与针织毛衣批发实拍 | PETCIRCLE',
    captionEn: 'Computerized jacquard dog sweaters and washed denim jackets ready for wholesale and OEM/ODM.',
    captionZh: '电脑提花宠物毛衣与水洗牛仔外套批发及 OEM/ODM 实拍。',
    isShort: true,
  },
  holiday: {
    id: 'n_euMcL2Od0',
    titleEn: 'Christmas Dog Hoodies & Reindeer Jacquard Sweaters | PETCIRCLE',
    titleZh: '圣诞宠物卫衣与提花毛衣批发实拍 | PETCIRCLE',
    captionEn: 'Holiday dog apparel production highlights for Q4 boutique and distributor programs.',
    captionZh: '面向第四季度海外旺季的圣诞宠物卫衣与提花毛衣实拍。',
    isShort: true,
  },
  factory: {
    id: 'mtksKsIaizQ',
    titleEn: 'From Patterning & Embroidery to Finished Pet Apparel Collections | PETCIRCLE',
    titleZh: '从打版刺绣到成衣出货：PETCIRCLE 宠物服装工厂实拍',
    captionEn: 'Full OEM/ODM production flow in Kunshan, China: pattern grading, embroidery, sewing, and finishing.',
    captionZh: '昆山工厂从打版放码、刺绣、车缝到后整出货的全流程实拍。',
    isShort: false,
  },
};

const TOPIC_VIDEO_KEY = {
  'blank-dog-clothes': 'blanks',
  'porch-goose-outfits': 'goose',
  'dog-wedding-formal-wear': 'wedding',
  'dog-knitwear-sweaters': 'knitwear',
};

const GUIDE_VIDEO_KEY = {
  'blank-dog-clothes-customization': 'blanks',
  'blank-dog-hoodies-dtf-htv-printing-guide': 'blanks',
  'cotton-vs-fleece-blank-dog-clothes': 'blanks',
  'start-pet-apparel-brand-500-pcs-private-label': 'blanks',
  'blank-dog-apparel-size-ratio-wholesale-ordering': 'blanks',
  'porch-goose-outfits-wholesale-guide': 'goose',
  'porch-goose-outfits-seasonal-wholesale-guide': 'goose',
  'wholesale-dog-wedding-dresses-guide': 'wedding',
  'dog-wedding-dress-tuxedo-wholesale-sizing-moq': 'wedding',
  'dog-denim-knitwear-oem-guide': 'knitwear',
  'dog-knitwear-sweater-yarn-gauge-oem-guide': 'knitwear',
  'holiday-pet-apparel-wholesale-timeline': 'holiday',
  'private-label-oem-pet-apparel': 'factory',
  'pet-apparel-sizing-guide': 'factory',
};

export function videoForTopic(slug) {
  const key = TOPIC_VIDEO_KEY[slug];
  return key ? VIDEO_MAP[key] : null;
}

export function videoForGuide(slug) {
  const key = GUIDE_VIDEO_KEY[slug];
  return key ? VIDEO_MAP[key] : null;
}

export function YouTubeFacade({video, lang = 'en'}) {
  const [playing, setPlaying] = useState(false);
  if (!video) return null;

  const isZh = lang === 'zh';
  const title = isZh ? video.titleZh : video.titleEn;
  const caption = isZh ? video.captionZh : video.captionEn;
  const watchUrl = `https://www.youtube.com/watch?v=${video.id}`;
  const embedUrl = `https://www.youtube-nocookie.com/embed/${video.id}?autoplay=1&rel=0`;
  const thumbUrl = `https://i.ytimg.com/vi/${video.id}/hqdefault.jpg`;

  return (
    <section className="yt-embed-section" aria-label={isZh ? '工厂实拍视频' : 'Factory Video Preview'}>
      <div className="yt-embed-head">
        <div>
          <span className="eyebrow">{isZh ? '工厂与样品实拍' : 'Factory & Sample Video'}</span>
          <h2>{title}</h2>
          <p>{caption}</p>
        </div>
        <a className="text-link yt-watch-link" href={watchUrl} target="_blank" rel="noopener noreferrer">
          <span>{isZh ? '在 YouTube 观看' : 'Watch on YouTube'}</span>
          <ArrowSquareOut size={16} aria-hidden="true" />
        </a>
      </div>
      <div className={`yt-facade-frame${video.isShort ? ' is-short' : ''}`}>
        {playing ? (
          <iframe
            className="yt-facade-player"
            src={embedUrl}
            title={title}
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
          />
        ) : (
          <button
            type="button"
            className="yt-facade-btn"
            onClick={() => setPlaying(true)}
            aria-label={isZh ? `播放视频：${title}` : `Play video: ${title}`}
          >
            <img src={thumbUrl} alt={title} loading="lazy" />
            <span className="yt-facade-play">
              <Play size={18} weight="fill" aria-hidden="true" />
              <span>{isZh ? '点击播放' : 'Play Video'}</span>
            </span>
          </button>
        )}
      </div>
    </section>
  );
}
