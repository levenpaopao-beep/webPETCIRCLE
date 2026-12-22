import React, {useState} from 'react';
import {ArrowSquareOut, Play} from '@phosphor-icons/react';
import {videoForTopic, videoForGuide} from './youtube-data.js';

export {videoForTopic, videoForGuide};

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
