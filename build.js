// Build the site: copy the Material 3 theme and the "All pages" bar into every page, then
// write index.html from each page's <title>, description and category meta tags.
// Safe to run any number of times: it replaces what it added last time.
import { readdir, readFile, writeFile } from 'node:fs/promises';

const SITE = 'https://artifacts.sjf.gdn/';   // absolute, so the link also works in copies hosted elsewhere
const ORDER = ['Programming', 'AI and machine learning', 'Security', 'Engineering practice'];
const BACK_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20z"/></svg>';

const css = await readFile('theme/md3.css', 'utf8');
const style = `<style id="md3">\n${css}</style>`;
const game = await readFile('theme/game.js', 'utf8');
const highlight = await readFile('theme/highlight.js', 'utf8');
// Last thing in <body>, so each page's own script has already drawn its checkboxes.
const withGame = (s, page) => {
    s = s.replace(/<script id="md3-(?:game|code)"[\s\S]*?<\/script>\n?/g, '');
    const at = s.lastIndexOf('</body>');
    const code = /<pre data-(?:run|lang)=/.test(s) ? `<script id="md3-code">\n${highlight}</script>\n` : '';   // colours for code samples
    return `${s.slice(0, at)}${code}<script id="md3-game" data-page="${page}">\n${game}</script>\n${s.slice(at)}`;
};
const meta = (s, name) => (s.match(new RegExp(`<meta name="${name}" content="([^"]*)"`)) || [])[1] || '';

const pages = [];
for (const file of (await readdir('.')).filter((f) => f.endsWith('.html') && f !== 'index.html').sort()) {
    let s = await readFile(file, 'utf8');
    const title = (s.match(/<title>([^<]*)<\/title>/) || [])[1] || file;   // already HTML-escaped
    const bar = `<!--md3-bar--><header class="md3-bar"><a class="md3-home" href="${SITE}">${BACK_ICON}All pages</a>`
        + `<span class="md3-title">${title}</span></header><!--/md3-bar-->`;
    s = s.replace(/<style id="md3">[\s\S]*?<\/style>\n?/, '').replace(/<!--md3-bar-->[\s\S]*?<!--\/md3-bar-->/, '');
    if (!s.includes('</head>') || !/<body[^>]*>/.test(s)) throw new Error(`${file}: no </head> or <body>`);
    s = s.replace('</head>', `${style}\n</head>`).replace(/<body[^>]*>/, (m) => m + bar);
    await writeFile(file, withGame(s, file));
    pages.push({ file, title, desc: meta(s, 'description'), cat: meta(s, 'category') || 'Other' });
}

const cats = [...new Set([...ORDER, ...pages.map((p) => p.cat)])].filter((c) => pages.some((p) => p.cat === c));
const cards = (c) => pages.filter((p) => p.cat === c).map((p) => `
    <a class="card" href="${p.file}">
      <h3>${p.title}</h3>
      <p>${p.desc}</p>
      <span class="open">Open</span>
    </a>`).join('');

await writeFile('index.html', withGame(`<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Artifacts</title>
<meta name="description" content="Study guides and curricula: programming, AI, security and engineering practice.">
${style}
<style>
main{max-width:1240px;margin:0 auto;padding:24px max(16px,4vw) 64px}
main > section{background:none;border-radius:0}
.hero h1{font:400 45px/52px var(--md-font);margin:24px 0 8px}
.hero p{font:400 16px/24px var(--md-font);color:var(--md-sys-color-on-surface-variant);margin:0 0 16px;max-width:70ch}
h2{font:400 24px/32px var(--md-font);margin:40px 0 16px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:16px}
.card{display:flex;flex-direction:column;gap:8px;padding:20px;border-radius:var(--md-shape-m);text-decoration:none;
  background:var(--md-sys-color-surface-container-low);color:var(--md-sys-color-on-surface);
  box-shadow:var(--md-elev-1);transition:box-shadow .2s,background .2s}
.card:hover{box-shadow:var(--md-elev-2);background:var(--md-sys-color-surface-container)}
.card h3{font:400 22px/28px var(--md-font);margin:0}
.card p{font:400 14px/20px var(--md-font);color:var(--md-sys-color-on-surface-variant);margin:0;flex:1}
.card .open{align-self:flex-start;margin-top:8px;height:40px;padding:0 24px;border-radius:20px;display:inline-flex;align-items:center;
  font:500 14px/20px var(--md-font);letter-spacing:.1px;background:var(--md-sys-color-primary);color:var(--md-sys-color-on-primary)}
.count{font:500 14px/20px var(--md-font);color:var(--md-sys-color-on-surface-variant)}
@media (max-width:600px){.hero h1{font-size:36px;line-height:44px}}
</style>
</head>
<body>
<main>
  <header class="hero">
    <h1>Artifacts</h1>
    <p>Study guides and curricula I use to learn and to sharpen old skills. Most have exercises with real, checked output; your progress is saved in your browser.</p>
    <span class="count">${pages.length} pages</span>
  </header>
${cats.map((c) => `  <section>\n    <h2>${c}</h2>\n    <div class="grid">${cards(c)}\n    </div>\n  </section>`).join('\n')}
</main>
</body>
</html>
`, 'index.html'));
console.log(`themed ${pages.length} pages, wrote index.html`);
