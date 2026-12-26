import React, { useEffect, useState } from 'react';
import { api } from './lib';
import { Topic } from './topics';
import { translator } from './i18n';
import { guideBySlug } from './guides-data';
const fields = {
  title: '英文网页标题',
  titleZh: '中文网页标题',
  desc: '英文搜索描述',
  descZh: '中文搜索描述',
  h1: '英文主标题',
  h1Zh: '中文主标题',
  body: '英文正文',
  bodyZh: '中文正文',
};
const statuses = ['已加入', '优先核图', '待确认', '自动加入', '人工加入', '人工排除', '未加入'];
function exportRows(rows, slug) {
  const csv = [
    ['款号', '名称', '来源分类', '官网分类', '状态', '匹配依据'],
    ...rows.map((p) => [p.code, p.name, p.source, p.category, p.status, p.reason]),
  ]
    .map((r) =>
      r
        .map(
          (x) =>
            '"' +
            String(x)
              .replace(/^[=+@-]/, "'$&")
              .replaceAll('"', '""') +
            '"',
        )
        .join(','),
    )
    .join('\r\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv' }));
  a.download = slug + '.csv';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function TopicAdmin({ categories }) {
  const [open, toggle] = useState(false),
    [slug, select] = useState('blank-dog-clothes'),
    [data, set] = useState(null),
    [draft, edit] = useState(null),
    [message, say] = useState(''),
    [busy, wait] = useState(false),
    [search, query] = useState(''),
    [category, filter] = useState(''),
    [status, show] = useState('已加入'),
    [checked, check] = useState([]),
    [page, go] = useState(0),
    [preview, view] = useState(null),
    [lang, switchLang] = useState('en');
  const path = '/admin/topics?slug=' + slug;
  const load = (d) => {
    set(d);
    edit(d.config);
    check([]);
    go(0);
    view(null);
  };
  useEffect(() => {
    if (!open) return;
    let active = true;
    set(null);
    say('正在读取…');
    api(path)
      .then((d) => {
        if (active) {
          load(d);
          say('');
        }
      })
      .catch((e) => {
        if (active) say(e.message);
      });
    return () => {
      active = false;
    };
  }, [open, slug]);
  const dirty = data && draft !== data.config;
  function leave() {
    return !busy && (!dirty || window.confirm('放弃未保存的专题修改？'));
  }
  if (!open)
    return (
      <button className="btn small" onClick={() => toggle(true)}>
        {'SEO 专题管理'}
      </button>
    );
  if (!data)
    return (
      <div>
        <button onClick={() => toggle(false)}>{'返回'}</button> {message}
      </div>
    );
  function patch(change) {
    edit({ ...draft, ...change });
    view(null);
    say('尚未保存');
  }
  async function save(preview) {
    if (busy) return;
    wait(true);
    say(preview ? '正在生成预览…' : '正在保存…');
    try {
      const d = await api(path, { config: draft, rev: data.rev, preview });
      if (preview) {
        view(d);
        say('预览中');
      } else {
        load(d);
        say('已保存');
      }
    } catch (e) {
      say(e.message + '。修改已保留，请核对记录后再提交。');
    } finally {
      wait(false);
    }
  }
  const catNames = Object.fromEntries(categories.map((c) => [c.id, c.zh]));
  const items = data.items.map((p) => ({ ...p, status: draft.rules[p.code] || p.status }));
  const matches = (p, v) =>
    !v ||
    v === p.status ||
    (v === '已加入' && p.status.endsWith('加入')) ||
    (v === '优先核图' && p.status === '待确认' && p.reason.includes('需看图'));
  const rows = items.filter(
    (p) =>
      matches(p, status) &&
      (!category || category === p.category) &&
      [p.code, p.name, p.en, p.source].join(' ').toLowerCase().includes(search.toLowerCase().trim()),
  );
  const current = rows.slice(page * 24, page * 24 + 24);
  function reset() {
    go(0);
    check([]);
  }
  function batch(value) {
    const rules = { ...draft.rules };
    checked.forEach((k) => (rules[k] = value));
    const keep = (k) => value === '人工加入' || !checked.includes(k);
    patch({ rules, pins: draft.pins.filter(keep), hero: draft.hero.filter(keep) });
    reset();
  }
  const text = (k, label) => (
    <label key={k} className="field">
      {label}
      <textarea value={draft[k]} onChange={(e) => patch({ [k]: e.target.value })} />
    </label>
  );
  const order = (k, label) => (
    <label className="field">
      {label}
      <input
        value={draft[k].join(',')}
        onChange={(e) =>
          patch({ [k]: e.target.value ? e.target.value.split(/[,，]/).map((s) => s.trim()) : [] })
        }
      />
    </label>
  );
  return (
    <section className="seo-admin">
      <div className="topic-actions">
        <h2>{'SEO 专题管理'}</h2>
        <button onClick={() => leave() && toggle(false)}>{'收起'}</button>
      </div>
      <fieldset disabled={busy}>
        <div className="topic-actions">
          <select
            value={slug}
            onChange={(e) => {
              if (leave()) {
                select(e.target.value);
                query('');
                filter('');
                show('已加入');
              }
            }}
          >
            {Object.entries(data.topics).map(([k, n]) => (
              <option value={k} key={k}>
                {n}
              </option>
            ))}
          </select>
          <label>
            <input
              type="checkbox"
              checked={draft.enabled}
              onChange={() => patch({ enabled: !draft.enabled })}
            />
            {' 启用'}
          </label>
          <a target="_blank" rel="noreferrer" href={'/collection/' + slug}>
            {'/collection/' + slug}
          </a>
        </div>
        <p>
          {(data.config.enabled ? '已启用' : '已停用') +
            ' · 已保存 ' +
            data.total +
            ' 款 · ' +
            new Date(data.updated).toLocaleString('zh-CN') +
            ' · 访问 ' +
            (data.stats.view || 0) +
            ' · WhatsApp 点击 ' +
            (data.stats.whatsapp || 0) +
            ' · 成功询价 ' +
            (data.stats.quote || 0)}
        </p>
        <details>
          <summary>{'编辑中英文内容、问答、海报和指南'}</summary>
          <div className="seo-fields">{Object.entries(fields).map(([k, v]) => text(k, v))}</div>
          {draft.faq.map((row, i) => (
            <div key={i}>
              <div className="seo-fields">
                {row.map((x, j) => (
                  <label key={j}>
                    {['英文问题', '英文回答', '中文问题', '中文回答'][j]}
                    <textarea
                      value={x}
                      onChange={(e) =>
                        patch({
                          faq: draft.faq.map((r, a) =>
                            a === i ? r.map((s, b) => (b === j ? e.target.value : s)) : r,
                          ),
                        })
                      }
                    />
                  </label>
                ))}
              </div>
              <button
                disabled={draft.faq.length < 2}
                onClick={() => patch({ faq: draft.faq.filter((_, a) => a !== i) })}
              >
                {'移除此组问答'}
              </button>
            </div>
          ))}
          <button onClick={() => patch({ faq: [...draft.faq, ['', '', '', '']] })}>{'添加问答'}</button>
          {order('hero', '海报款号（最多 3 款，用逗号分隔，不足自动补位）')}
          <div className="topic-actions">
            {data.guides.map((k) => (
              <label key={k}>
                <input
                  type="checkbox"
                  checked={draft.guides.includes(k)}
                  onChange={(e) =>
                    patch({
                      guides: e.target.checked ? [...draft.guides, k] : draft.guides.filter((v) => v !== k),
                    })
                  }
                />
                {guideBySlug(k).h1Zh}
              </label>
            ))}
          </div>
        </details>
        {order('pins', '推荐顺序（按先后填写款号，用逗号分隔）')}
        <div className="topic-actions">
          <input
            placeholder={'款号、品名或来源分类'}
            value={search}
            onChange={(e) => {
              query(e.target.value);
              reset();
            }}
          />
          <select
            value={category}
            onChange={(e) => {
              filter(e.target.value);
              reset();
            }}
          >
            <option value="">{'全部分类'}</option>
            {Object.entries(catNames).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <select
            value={status}
            onChange={(e) => {
              show(e.target.value);
              reset();
            }}
          >
            <option value="">{'全部状态'}</option>
            {statuses.map((v) => (
              <option key={v} value={v}>
                {v + ' (' + items.filter((p) => matches(p, v)).length + ')'}
              </option>
            ))}
          </select>
          <button onClick={() => exportRows(rows, slug)}>{'导出筛选结果 (' + rows.length + ')'}</button>
        </div>
        <div className="topic-actions">
          <label>
            <input
              type="checkbox"
              checked={!!current.length && current.every((p) => checked.includes(p.code))}
              onChange={(e) =>
                check(
                  e.target.checked
                    ? [...new Set([...checked, ...current.map((p) => p.code)])]
                    : checked.filter((k) => !current.some((p) => p.code === k)),
                )
              }
            />
            {' 本页全选 · 已选 ' + checked.length}
          </label>
          {['人工加入', '人工排除', '待确认'].map((v, i) => (
            <button disabled={!checked.length} key={v} onClick={() => batch(v)}>
              {['确认加入', '移出并排除', '转待确认'][i]}
            </button>
          ))}
        </div>
        <div className="seo-commit">
          <button className="btn" disabled={!dirty} onClick={() => save(false)}>
            {'保存修改'}
          </button>
          <button onClick={() => save(true)}>{'预览'}</button>
          <span role="status">{message}</span>
        </div>
        {preview && (
          <>
            <button onClick={() => switchLang(lang === 'en' ? 'zh' : 'en')}>{'切换中英文'}</button>
            <button onClick={() => view(null)}>{'关闭预览'}</button>
            <div inert={true}>
              <Topic route={'topic/' + slug} initial={preview} preview lang={lang} t={translator(lang)} />
            </div>
          </>
        )}
        <div className="seo-items">
          {current.map((p) => (
            <div key={p.code}>
              <label>
                <input
                  type="checkbox"
                  checked={checked.includes(p.code)}
                  onChange={(e) =>
                    check(e.target.checked ? [...checked, p.code] : checked.filter((x) => x !== p.code))
                  }
                />
                <img loading="lazy" src={p.image} alt={p.name} />
                <span>
                  {p.code}
                  <br />
                  {p.name}
                  <br />
                  {catNames[p.category]} / {p.source}
                  <br />
                  {p.status} {p.reason}
                </span>
              </label>
              {p.status.endsWith('加入') && (
                <button
                  onClick={() =>
                    patch({
                      pins: draft.pins.includes(p.code)
                        ? draft.pins.filter((k) => k !== p.code)
                        : [...draft.pins, p.code],
                    })
                  }
                >
                  {draft.pins.includes(p.code) ? '取消置顶 ' + (draft.pins.indexOf(p.code) + 1) : '置顶'}
                </button>
              )}
            </div>
          ))}
        </div>
        <div className="topic-actions">
          <button disabled={!page} onClick={() => go(page - 1)}>
            {'上一页'}
          </button>
          {page + 1} / {Math.max(1, Math.ceil(rows.length / 24))}
          <button disabled={(page + 1) * 24 >= rows.length} onClick={() => go(page + 1)}>
            {'下一页'}
          </button>
        </div>
        <details>
          <summary>{'操作记录'}</summary>
          {data.log.map((r) => (
            <p key={r.rev}>{r.stamp + ' 管理员 ' + r.actor + ' · ' + r.detail}</p>
          ))}
        </details>
      </fieldset>
    </section>
  );
}
