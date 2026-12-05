#!/usr/bin/env node
// Dựng infographic từ file spec JSON -> PNG (mỗi trang 1 ảnh), tuỳ chọn PDF và MP4.
// Cần: Node 18+, Playwright (có Chromium). ffmpeg chỉ cần khi dùng --mp4.
//
//   node render.mjs <spec.json> [-o <thư mục ra>] [--pdf] [--mp4 [giây/trang]] [--scale 2] [--draft]
//
// Spec chưa có "status": "approved" thì luôn xuất BẢN NHÁP (có watermark, tên file đuôi -draft).

import { readFileSync, writeFileSync, mkdirSync, existsSync, rmSync } from 'node:fs';
import { dirname, resolve, join, basename, isAbsolute } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';

const HERE = dirname(fileURLToPath(import.meta.url));
const FONTS = resolve(HERE, '../assets/fonts');

// ---------- tham số ----------
const SIZES = {
  story:     { w: 1080, h: 1920, pad: [200, 80, 300, 80] }, // chừa vùng UI của Reels/TikTok/Story
  portrait:  { w: 1080, h: 1350, pad: [90, 80, 80, 80] },   // carousel Instagram/Facebook 4:5
  square:    { w: 1080, h: 1080, pad: [80, 80, 70, 80] },
  landscape: { w: 1920, h: 1080, pad: [80, 110, 70, 110] }, // slide, YouTube
};

// Màu nền/chữ theo theme. Bảng màu nhiều loại (segments) theo thứ tự cố định, đã kiểm tra mù màu
// cho các cặp kề nhau (bảng màu mặc định của skill dataviz).
const THEMES = {
  light: {
    surface: '#ffffff', surface2: '#f3f5f8', line: '#e3e7ee',
    text: '#191919', text2: '#5c6370', accent: '#257de0', muted: '#c9d3e0',
    series: ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'],
  },
  dark: {
    surface: '#15171c', surface2: '#21252d', line: '#2f343e',
    text: '#efefef', text2: '#a3a9b5', accent: '#338ced', muted: '#3b4555',
    series: ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'],
  },
  warm: {
    surface: '#fbf6ee', surface2: '#f2e9db', line: '#e6dac6',
    text: '#2a1f14', text2: '#6b5b4b', accent: '#c2410c', muted: '#e4cdb5',
    series: ['#c2410c', '#257de0', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'],
  },
};

const BLOCKS = ['title', 'stats', 'bars', 'segments', 'list', 'compare', 'quote', 'callout', 'timeline', 'text', 'image', 'divider'];

// ---------- tiện ích ----------
function die(msg) { console.error('Lỗi: ' + msg); process.exit(1); }

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// **đậm** -> nhấn màu; xuống dòng giữ nguyên
const rich = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br>');

const nf = (v, digits) => typeof v === 'number'
  ? new Intl.NumberFormat('vi-VN', { maximumFractionDigits: digits ?? 1 }).format(v)
  : esc(v);

function hexToRgb(h) {
  const m = h.replace('#', '').match(/^([0-9a-f]{6})$/i);
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function lum(h) {
  const c = hexToRgb(h).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
function contrast(a, b) { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); }
function mix(a, b, t) { // trộn 2 màu hex, t = tỉ lệ của b
  const [p, q] = [hexToRgb(a), hexToRgb(b)];
  return '#' + p.map((v, i) => Math.round(v + (q[i] - v) * t).toString(16).padStart(2, '0')).join('');
}
// chữ trắng hay đen trên nền màu
const inkOn = (bg) => (contrast(bg, '#ffffff') >= contrast(bg, '#111111') ? '#ffffff' : '#111111');

// ---------- dựng từng khối ----------
function renderBlock(b, ctx) {
  switch (b.type) {
    case 'title':
      return `<div class="b-title">
        ${b.kicker ? `<div class="kicker">${esc(b.kicker)}</div>` : ''}
        <h1>${rich(b.text)}</h1>
        ${b.sub ? `<p class="sub">${rich(b.sub)}</p>` : ''}
      </div>`;

    case 'stats': {
      const items = b.items || [];
      const cols = b.columns || (items.length >= 3 ? 3 : items.length || 1);
      return `<div class="b-stats" style="--cols:${cols}">
        ${b.title ? `<h2>${rich(b.title)}</h2>` : ''}
        <div class="grid">${items.map((it) => `
          <div class="tile">
            <div class="value">${nf(it.value)}${it.unit ? `<span class="unit">${esc(it.unit)}</span>` : ''}</div>
            <div class="label">${rich(it.label)}</div>
            ${it.note ? `<div class="note">${rich(it.note)}</div>` : ''}
          </div>`).join('')}
        </div></div>`;
    }

    case 'bars': { // 1 chuỗi số liệu, thanh ngang; tô màu nhấn cho mục highlight, còn lại màu nhạt
      const items = b.items || [];
      const max = b.max ?? (Math.max(...items.map((i) => Number(i.value) || 0), 0) || 1);
      const hl = [].concat(b.highlight ?? []);
      const unit = b.unit ? `<span class="unit">${esc(b.unit)}</span>` : '';
      return `<div class="b-bars">
        ${b.title ? `<h2>${rich(b.title)}</h2>` : ''}
        <div class="rows">${items.map((it) => {
          const on = hl.length === 0 || hl.includes(it.label);
          const pct = Math.max(0, Math.min(100, (Number(it.value) / max) * 100));
          return `<div class="row${on ? ' on' : ''}">
            <div class="lbl">${esc(it.label)}</div>
            <div class="track"><div class="bar" style="width:${pct}%"></div>
              <div class="val">${nf(Number(it.value), b.digits)}${unit}</div></div>
          </div>`;
        }).join('')}</div>
        ${b.note ? `<p class="note">${rich(b.note)}</p>` : ''}
      </div>`;
    }

    case 'segments': { // 1 tổng thể chia phần (tỉ trọng)
      const items = (b.items || []).filter((i) => Number(i.value) > 0);
      if (items.length > 8) die(`khối segments "${b.title || ''}" có ${items.length} phần; tối đa 8, gộp phần nhỏ vào "Khác".`);
      const sum = items.reduce((s, i) => s + Number(i.value), 0) || 1;
      const color = (i) => ctx.theme.series[i % 8];
      return `<div class="b-seg">
        ${b.title ? `<h2>${rich(b.title)}</h2>` : ''}
        <div class="segbar">${items.map((it, i) => {
          const pct = (Number(it.value) / sum) * 100;
          return `<div class="part" style="flex:${Number(it.value)};background:${color(i)};color:${inkOn(color(i))}">${pct >= 9 ? `${nf(pct, 0)}%` : ''}</div>`;
        }).join('')}</div>
        <div class="legend">${items.map((it, i) => `
          <div class="li"><span class="sw" style="background:${color(i)}"></span>
          <span class="name">${esc(it.label)}</span><span class="pct">${nf((Number(it.value) / sum) * 100, 0)}%</span></div>`).join('')}
        </div>
        ${b.note ? `<p class="note">${rich(b.note)}</p>` : ''}
      </div>`;
    }

    case 'list': {
      const style = b.style || 'bullets'; // steps | bullets | check | cross
      return `<div class="b-list s-${style}">
        ${b.title ? `<h2>${rich(b.title)}</h2>` : ''}
        <ol>${(b.items || []).map((it, i) => {
          const o = typeof it === 'string' ? { text: it } : it;
          const mark = style === 'steps' ? String(i + 1) : style === 'check' ? '✓' : style === 'cross' ? '✕' : '';
          return `<li><span class="mk">${mark}</span><div>${o.title ? `<b>${rich(o.title)}</b>` : ''}${o.text ? `<span>${rich(o.text)}</span>` : ''}</div></li>`;
        }).join('')}</ol></div>`;
    }

    case 'compare': {
      const col = (c, cls) => `<div class="col ${cls}"><div class="head">${esc(c.title)}</div>
        <ul>${(c.items || []).map((t) => `<li>${rich(t)}</li>`).join('')}</ul></div>`;
      return `<div class="b-compare">${b.title ? `<h2>${rich(b.title)}</h2>` : ''}
        <div class="cols">${col(b.left || {}, 'left')}${col(b.right || {}, 'right')}</div></div>`;
    }

    case 'quote':
      return `<figure class="b-quote"><div class="qm">“</div><blockquote>${rich(b.text)}</blockquote>
        ${b.author ? `<figcaption>— ${esc(b.author)}</figcaption>` : ''}</figure>`;

    case 'callout':
      return `<div class="b-callout">${b.title ? `<b>${rich(b.title)}</b>` : ''}<p>${rich(b.text)}</p></div>`;

    case 'timeline':
      return `<div class="b-timeline">${b.title ? `<h2>${rich(b.title)}</h2>` : ''}
        <ol>${(b.items || []).map((it) => `<li><span class="dot"></span><div class="time">${esc(it.time)}</div><div class="txt">${rich(it.text)}</div></li>`).join('')}</ol></div>`;

    case 'text':
      return `<div class="b-text">${b.title ? `<h2>${rich(b.title)}</h2>` : ''}<p>${rich(b.text)}</p></div>`;

    case 'image': {
      const p = isAbsolute(b.src) ? b.src : resolve(ctx.specDir, b.src);
      if (!existsSync(p)) die(`không tìm thấy ảnh ${p}`);
      return `<figure class="b-image" style="height:${b.height ? b.height + 'px' : 'auto'}">
        <img src="${pathToFileURL(p)}" style="object-fit:${b.fit || 'cover'}">
        ${b.caption ? `<figcaption>${rich(b.caption)}</figcaption>` : ''}</figure>`;
    }

    case 'divider':
      return '<hr class="b-divider">';

    default:
      die(`khối "${b.type}" không hợp lệ. Dùng một trong: ${BLOCKS.join(', ')}`);
  }
}

// ---------- CSS ----------
function css(theme, size, spec) {
  const t = theme;
  const [pt, pr, pb, pl] = size.pad;
  const headFont = spec.headingFont === 'baloo' ? "'Baloo 2'" : "'Be Vietnam Pro'";
  const font = (name, file, weight) => `@font-face{font-family:'${name}';src:url('${pathToFileURL(join(FONTS, file))}');font-weight:${weight};}`;
  return `
${['Regular:400', 'Medium:500', 'SemiBold:600', 'Bold:700', 'ExtraBold:800'].map((x) => { const [n, w] = x.split(':'); return font('Be Vietnam Pro', `BeVietnamPro-${n}.ttf`, w); }).join('\n')}
@font-face{font-family:'Baloo 2';src:url('${pathToFileURL(join(FONTS, 'Baloo2.ttf'))}');font-weight:400 800;}
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#888}
.page{--s:1;position:relative;overflow:hidden;width:${size.w}px;height:${size.h}px;background:${t.surface};color:${t.text};
  font-family:'Be Vietnam Pro',sans-serif;font-size:calc(var(--s) * ${size.w > 1500 ? 30 : size.h >= 1800 ? 38 : 34}px);line-height:1.42;
  -webkit-font-smoothing:antialiased;page-break-after:always;break-after:page}
.frame{position:absolute;inset:0;padding:${pt}px ${pr}px ${pb}px ${pl}px;display:flex;flex-direction:column}
.top{display:flex;align-items:center;gap:.5em;font-size:.72em;font-weight:600;color:${t.text2};margin-bottom:1.1em;min-height:1.4em}
.top .logo{height:1.6em;width:auto}
.top .dotb{width:.7em;height:.7em;border-radius:50%;background:${t.accent}}
.content{flex:1;min-height:0;display:flex;flex-direction:column;gap:1.05em;justify-content:${{ top: 'flex-start', center: 'center', spread: 'space-between' }[spec.align || 'center'] || 'center'}}
.foot{display:flex;justify-content:space-between;align-items:flex-end;gap:1em;margin-top:1em;padding-top:.7em;border-top:2px solid ${t.line};
  font-size:.56em;color:${t.text2}}
.foot .src{max-width:78%}
.foot .pg{font-weight:700;color:${t.text}}
h1,h2{font-family:${headFont},sans-serif;color:${t.text};overflow-wrap:anywhere}
h1{font-size:2.35em;line-height:1.12;font-weight:800;letter-spacing:-.01em}
h2{font-size:1.12em;line-height:1.25;font-weight:700;margin-bottom:.55em}
strong{color:${t.accent};font-weight:800}
.note{font-size:.62em;color:${t.text2};margin-top:.5em}
.kicker{display:inline-block;font-size:.62em;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:${inkOn(t.accent)};
  background:${t.accent};padding:.35em .8em;border-radius:99px;margin-bottom:.8em}
.b-title .sub{font-size:1em;color:${t.text2};margin-top:.55em}
.b-stats .grid{display:grid;grid-template-columns:repeat(var(--cols),1fr);gap:.55em}
.tile{background:${t.surface2};border-radius:.55em;padding:.75em .8em}
.tile .value{font-family:${headFont},sans-serif;font-size:2.1em;line-height:1.05;font-weight:800;color:${t.accent};letter-spacing:-.02em}
.tile .unit{font-size:.48em;font-weight:700;margin-left:.15em}
.tile .label{font-size:.72em;font-weight:600;margin-top:.35em;line-height:1.3}
.tile .note{margin-top:.3em}
.b-bars .rows{display:flex;flex-direction:column;gap:.42em}
.b-bars .row{display:grid;grid-template-columns:minmax(0,34%) 1fr;align-items:center;gap:.6em}
.b-bars .lbl{font-size:.74em;font-weight:500;color:${t.text2};text-align:right;line-height:1.2}
.b-bars .row.on .lbl{color:${t.text};font-weight:700}
.b-bars .track{display:flex;align-items:center;gap:.4em;min-width:0}
.b-bars .bar{height:.95em;min-width:4px;background:${t.muted};border-radius:0 4px 4px 0}
.b-bars .row.on .bar{background:${t.accent}}
.b-bars .val{font-size:.74em;font-weight:700;white-space:nowrap;color:${t.text}}
.b-bars .val .unit{font-weight:500;color:${t.text2};margin-left:.12em}
.segbar{display:flex;gap:2px;height:1.25em;border-radius:4px;overflow:hidden}
.segbar .part{display:flex;align-items:center;padding-left:.4em;font-size:.6em;font-weight:700;min-width:0;border-radius:4px}
.legend{display:flex;flex-wrap:wrap;gap:.35em 1.3em;margin-top:.6em}
.legend .li{display:flex;align-items:center;gap:.45em;font-size:.7em}
.legend .sw{width:.85em;height:.85em;border-radius:3px;flex:none}
.legend .pct{font-weight:700;margin-left:.1em}
.b-list ol{list-style:none;display:flex;flex-direction:column;gap:.6em}
.b-list li{display:flex;gap:.65em;align-items:flex-start}
.b-list .mk{flex:none;width:1.55em;height:1.55em;border-radius:50%;display:flex;align-items:center;justify-content:center;
  font-weight:800;font-size:.8em;background:${t.accent};color:${inkOn(t.accent)};margin-top:.08em}
.b-list.s-bullets .mk{width:.55em;height:.55em;margin:.55em .35em 0 .35em}
.b-list.s-cross .mk{background:${t.text2};color:${inkOn(t.text2)}}
.b-list li b{display:block;font-size:.95em;line-height:1.3}
.b-list li span:not(.mk){display:block;font-size:.8em;color:${t.text2};line-height:1.4}
.b-list li div > span:only-child{color:${t.text};font-size:.88em}
.b-compare .cols{display:grid;grid-template-columns:1fr 1fr;gap:.55em}
.b-compare .col{border-radius:.55em;overflow:hidden;background:${t.surface2}}
.b-compare .head{padding:.5em .7em;font-weight:800;font-size:.85em;background:${t.muted};color:${inkOn(t.muted)}}
.b-compare .right .head{background:${t.accent};color:${inkOn(t.accent)}}
.b-compare ul{list-style:none;padding:.55em .7em;display:flex;flex-direction:column;gap:.45em;font-size:.74em}
.b-compare li{padding-left:1.1em;position:relative}
.b-compare li:before{content:'•';position:absolute;left:0;color:${t.text2}}
.b-compare .right li:before{content:'✓';color:${t.accent};font-weight:800}
.b-quote{background:${t.surface2};border-radius:.6em;padding:.6em .9em .8em}
.b-quote .qm{font-family:Georgia,serif;font-size:3em;line-height:.8;color:${t.accent};height:.55em}
.b-quote blockquote{font-size:1.02em;font-weight:600;line-height:1.38}
.b-quote figcaption{font-size:.66em;color:${t.text2};margin-top:.5em}
.b-callout{border-left:.28em solid ${t.accent};background:${mix(t.surface, t.accent, 0.1)};border-radius:0 .5em .5em 0;padding:.65em .85em}
.b-callout b{display:block;margin-bottom:.2em}
.b-callout p{font-size:.86em}
.b-timeline ol{list-style:none;position:relative;padding-left:1.4em;display:flex;flex-direction:column;gap:.65em}
.b-timeline ol:before{content:'';position:absolute;left:.32em;top:.4em;bottom:.4em;width:3px;background:${t.line};border-radius:2px}
.b-timeline li{position:relative}
.b-timeline .dot{position:absolute;left:-1.3em;top:.32em;width:.7em;height:.7em;border-radius:50%;background:${t.accent};box-shadow:0 0 0 4px ${t.surface}}
.b-timeline .time{font-size:.66em;font-weight:800;color:${t.accent};text-transform:uppercase;letter-spacing:.05em}
.b-timeline .txt{font-size:.84em}
.b-text p{font-size:.9em}
.b-image{border-radius:.6em;overflow:hidden;display:flex;flex-direction:column}
.b-image img{width:100%;height:100%;min-height:0;flex:1;display:block}
.b-image figcaption{font-size:.6em;color:${t.text2};padding-top:.35em}
.b-divider{border:none;border-top:2px dashed ${t.line}}
.draft{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;pointer-events:none}
.draft span{transform:rotate(-30deg);font-weight:800;font-size:${Math.round(size.w / 11)}px;color:rgba(220,38,38,.16);white-space:nowrap;
  border:8px solid rgba(220,38,38,.16);padding:.1em .4em;border-radius:.2em}
`;
}

function pageHtml(page, i, n, spec, ctx, draft) {
  const brand = spec.brand || {};
  const logo = brand.logo ? `<img class="logo" src="${pathToFileURL(resolve(ctx.specDir, brand.logo))}">` : '<span class="dotb"></span>';
  const top = brand.name || brand.handle ? `<div class="top">${logo}<span>${esc(brand.name || brand.handle)}</span></div>` : '';
  const src = page.source ?? spec.source;
  const right = [brand.handle && brand.name ? esc(brand.handle) : '', n > 1 ? `<span class="pg">${i + 1}/${n}</span>` : ''].filter(Boolean).join(' · ');
  const foot = src || right ? `<div class="foot"><div class="src">${src ? esc(src) : ''}</div><div>${right}</div></div>` : '';
  return `<section class="page" id="p${i + 1}"><div class="frame">${top}
    <div class="content"${page.align ? ` style="justify-content:${{ top: 'flex-start', center: 'center', spread: 'space-between' }[page.align]}"` : ''}>
      ${(page.blocks || []).map((b) => renderBlock(b, ctx)).join('\n')}
    </div>${foot}</div>
    ${draft ? '<div class="draft"><span>BẢN NHÁP · CHƯA DUYỆT</span></div>' : ''}</section>`;
}

// ---------- main ----------
function parseArgs(argv) {
  const a = { spec: null, out: null, pdf: false, mp4: 0, scale: 1, draft: false };
  for (let i = 0; i < argv.length; i++) {
    const x = argv[i];
    if (x === '-o' || x === '--out') a.out = argv[++i];
    else if (x === '--pdf') a.pdf = true;
    else if (x === '--mp4') { const n = Number(argv[i + 1]); if (n > 0) { a.mp4 = n; i++; } else a.mp4 = 4; }
    else if (x === '--scale') a.scale = Number(argv[++i]) || 1;
    else if (x === '--draft') a.draft = true;
    else if (!a.spec) a.spec = x;
    else die(`tham số lạ: ${x}`);
  }
  return a;
}

function loadPlaywright() {
  for (const base of [process.cwd() + '/', import.meta.url]) {
    try { return createRequire(base)('playwright'); } catch { /* thử chỗ khác */ }
  }
  try { return createRequire(execFileSync('npm', ['root', '-g']).toString().trim() + '/')('playwright'); } catch { /* */ }
  die('chưa có Playwright. Cài: npm i -g playwright && npx playwright install chromium');
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (!args.spec) {
    console.log('Dùng: node render.mjs <spec.json> [-o thư_mục] [--pdf] [--mp4 [giây/trang]] [--scale 2] [--draft]');
    process.exit(1);
  }
  const specPath = resolve(args.spec);
  let spec;
  try { spec = JSON.parse(readFileSync(specPath, 'utf8')); } catch (e) { die(`không đọc được ${specPath}: ${e.message}`); }

  const size = typeof spec.size === 'object' ? { pad: [90, 80, 80, 80], ...spec.size } : SIZES[spec.size || 'portrait'];
  if (!size) die(`size "${spec.size}" không hợp lệ: ${Object.keys(SIZES).join(', ')} hoặc {"w":..,"h":..}`);
  const base = THEMES[spec.theme || 'light'];
  if (!base) die(`theme "${spec.theme}" không hợp lệ: ${Object.keys(THEMES).join(', ')}`);
  const theme = { ...base };
  const warnings = [];
  if (spec.brand?.accent) {
    if (!hexToRgb(spec.brand.accent)) die('brand.accent phải là mã hex dạng #rrggbb');
    theme.accent = spec.brand.accent;
    theme.series = [spec.brand.accent, ...base.series.slice(1)];
    theme.muted = mix(theme.surface, spec.brand.accent, 0.28);
  }
  const cr = contrast(theme.accent, theme.surface);
  if (cr < 3) warnings.push(`màu nhấn ${theme.accent} chỉ đạt độ tương phản ${cr.toFixed(2)}:1 trên nền ${theme.surface} (cần ≥ 3:1); chữ số lớn sẽ khó đọc. Chọn màu đậm hơn hoặc đổi theme.`);

  const pages = spec.pages || [];
  if (!pages.length) die('spec cần ít nhất 1 trang trong "pages"');
  const approved = spec.status === 'approved' && !args.draft;
  const draft = !approved;

  const specDir = dirname(specPath);
  const outDir = resolve(args.out || join(specDir, 'output'));
  mkdirSync(outDir, { recursive: true });
  const name = (spec.name || basename(specPath, '.json')).replace(/[^\p{L}\p{N}_-]+/gu, '-');
  const suffix = draft ? '-draft' : '';
  const ctx = { theme, specDir };

  const html = `<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>${esc(name)}</title>
<style>${css(theme, size, spec)}</style></head><body>
${pages.map((p, i) => pageHtml(p, i, pages.length, spec, ctx, draft)).join('\n')}
</body></html>`;
  const htmlPath = join(outDir, `${name}${suffix}.html`);
  writeFileSync(htmlPath, html);

  const { chromium } = loadPlaywright();
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: size.w, height: size.h }, deviceScaleFactor: args.scale });
  await page.goto(pathToFileURL(htmlPath).href);
  await page.evaluate(() => document.fonts.ready);

  // Tự co chữ cho vừa trang; báo nếu phải co quá nhiều (nội dung quá dài).
  const fit = await page.evaluate(() => [...document.querySelectorAll('.page')].map((pg) => {
    const c = pg.querySelector('.content');
    let s = 1;
    const over = () => c.scrollHeight > c.clientHeight + 1 || c.scrollWidth > c.clientWidth + 1;
    while (over() && s > 0.6) { s = Math.round((s - 0.03) * 100) / 100; pg.style.setProperty('--s', s); }
    return { s, overflow: over() };
  }));
  fit.forEach((f, i) => {
    if (f.overflow) warnings.push(`trang ${i + 1}: vẫn tràn sau khi co chữ còn ${Math.round(f.s * 100)}%; cắt bớt nội dung hoặc tách thành 2 trang.`);
    else if (f.s < 0.8) warnings.push(`trang ${i + 1}: phải co chữ còn ${Math.round(f.s * 100)}% mới vừa; nên bớt chữ cho dễ đọc trên điện thoại.`);
  });
  // Lưu lại HTML đã co để xem trước giống hệt ảnh
  await page.evaluate(() => document.querySelectorAll('.page').forEach((p) => p.setAttribute('style', p.getAttribute('style') || '')));
  writeFileSync(htmlPath, await page.content());

  const pngs = [];
  for (let i = 0; i < pages.length; i++) {
    const file = join(outDir, `${name}${suffix}-${String(i + 1).padStart(2, '0')}.png`);
    await page.locator(`#p${i + 1}`).screenshot({ path: file });
    pngs.push(file);
  }

  let pdfPath = null;
  if (args.pdf) {
    pdfPath = join(outDir, `${name}${suffix}.pdf`);
    await page.addStyleTag({ content: `@page{size:${size.w}px ${size.h}px;margin:0}html,body{background:none}` });
    await page.pdf({ path: pdfPath, width: `${size.w}px`, height: `${size.h}px`, printBackground: true, pageRanges: `1-${pages.length}` });
  }
  await browser.close();

  let mp4Path = null;
  if (args.mp4) mp4Path = makeMp4(pngs, args.mp4, size, join(outDir, `${name}${suffix}.mp4`));

  console.log(JSON.stringify({ status: draft ? 'draft' : 'approved', pages: pages.length, size: `${size.w}x${size.h}`,
    scale: args.scale, png: pngs, pdf: pdfPath, mp4: mp4Path, html: htmlPath, fit: fit.map((f) => f.s), warnings }, null, 2));
  if (draft) console.error('\nĐây là BẢN NHÁP. Khi người dùng duyệt nội dung, đặt "status": "approved" trong spec rồi chạy lại để xuất bản chính thức.');
}

// Ghép các trang thành video (chuyển cảnh mờ dần 0,4 giây), dùng cho Reels/Story.
function makeMp4(pngs, sec, size, out) {
  const W = size.w % 2 ? size.w + 1 : size.w, H = size.h % 2 ? size.h + 1 : size.h;
  const fade = pngs.length > 1 ? 0.4 : 0;
  const inputs = pngs.flatMap((p) => ['-loop', '1', '-t', String(sec + fade), '-i', p]);
  const scale = pngs.map((_, i) => `[${i}:v]scale=${W}:${H}:force_original_aspect_ratio=decrease,pad=${W}:${H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v${i}]`);
  let chain = '', last = 'v0';
  for (let i = 1; i < pngs.length; i++) {
    const outL = `x${i}`;
    chain += `;[${last}][v${i}]xfade=transition=fade:duration=${fade}:offset=${(sec * i).toFixed(2)}[${outL}]`;
    last = outL;
  }
  try {
    if (existsSync(out)) rmSync(out);
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', ...inputs, '-filter_complex', scale.join(';') + chain,
      '-map', `[${last}]`, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-movflags', '+faststart', out], { stdio: 'inherit' });
    return out;
  } catch (e) {
    console.error('Không tạo được MP4 (cần ffmpeg): ' + e.message);
    return null;
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
