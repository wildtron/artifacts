// Build the site: copy the Material 3 theme, the light/dark switch, the "All pages" bar and the self-update into every
// page, then write index.html from each page's <title>, description and category meta tags, and versions.json.
// Safe to run any number of times: it replaces what it added last time.
import { createHash } from 'node:crypto';
import { readdir, readFile, writeFile } from 'node:fs/promises';

const SITE = 'https://artifacts.sjf.gdn/';   // absolute, so the link also works in copies hosted elsewhere
const ORDER = ['Programming', 'AI and machine learning', 'Security', 'Engineering practice'];
const BACK_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20z"/></svg>';

const css = await readFile('theme/md3.css', 'utf8');
const mode = await readFile('theme/mode.js', 'utf8');
const style = `<script id="md3-mode">\n${mode}</script>\n<style id="md3">\n${css}</style>`;
const MODE_BUTTON = '<button class="md3-mode" type="button" aria-label="Switch to light mode" title="Switch to light mode">'
    + '<svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM11 1h2v3h-2zM11 20h2v3h-2zM1 11h3v2H1zM20 11h3v2h-3zM4.2 5.6l1.4-1.4 2.1 2.1-1.4 1.4zM16.3 17.7l1.4-1.4 2.1 2.1-1.4 1.4zM4.2 18.4l2.1-2.1 1.4 1.4-2.1 2.1zM16.3 6.3l2.1-2.1 1.4 1.4-2.1 2.1z"/></svg>'
    + '<svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 1 0 9 9c0-.5 0-.9-.1-1.4A5.4 5.4 0 0 1 13.4 3.1C12.9 3 12.5 3 12 3z"/></svg></button>';
const game = await readFile('theme/game.js', 'utf8');
const highlight = await readFile('theme/highlight.js', 'utf8');
const fresh = await readFile('theme/fresh.js', 'utf8');
const versions = {};   // page -> short hash of its text, so an open page can tell that it is old
// Last thing in <body>, so each page's own script has already drawn its checkboxes.
const withGame = (s, page) => {
    s = s.replace(/<script id="md3-(?:game|code|fresh)"[\s\S]*?<\/script>\n?/g, '');
    const at = s.lastIndexOf('</body>');
    const code = /<pre data-(?:run|lang)=/.test(s) ? `<script id="md3-code">\n${highlight}</script>\n` : '';   // colours for code samples
    const done = (version) => `${s.slice(0, at)}${code}<script id="md3-game" data-page="${page}">\n${game}</script>\n`
        + `<script id="md3-fresh" data-page="${page}" data-version="${version}">\n${fresh}</script>\n${s.slice(at)}`;
    versions[page] = createHash('sha256').update(done('')).digest('hex').slice(0, 12);
    return done(versions[page]);
};
const meta = (s, name) => (s.match(new RegExp(`<meta name="${name}" content="([^"]*)"`)) || [])[1] || '';

const pages = [];
for (const file of (await readdir('.')).filter((f) => f.endsWith('.html') && f !== 'index.html').sort()) {
    let s = await readFile(file, 'utf8');
    const title = (s.match(/<title>([^<]*)<\/title>/) || [])[1] || file;   // already HTML-escaped
    const bar = `<!--md3-bar--><header class="md3-bar"><a class="md3-home" href="${SITE}">${BACK_ICON}All pages</a>`
        + `<span class="md3-title">${title}</span>${MODE_BUTTON}</header><!--/md3-bar-->`;
    s = s.replace(/<script id="md3-mode">[\s\S]*?<\/script>\n?/, '').replace(/<style id="md3">[\s\S]*?<\/style>\n?/, '').replace(/<!--md3-bar-->[\s\S]*?<!--\/md3-bar-->/, '');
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
.hero{position:relative}.hero .md3-mode{position:absolute;top:0;right:0}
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
    ${MODE_BUTTON}
    <h1>Artifacts</h1>
    <p>Study guides and curricula I use to learn and to sharpen old skills. Most have exercises with real, checked output; your progress is saved in your browser.</p>
    <span class="count">${pages.length} pages</span>
  </header>
${cats.map((c) => `  <section>\n    <h2>${c}</h2>\n    <div class="grid">${cards(c)}\n    </div>\n  </section>`).join('\n')}
</main>
</body>
</html>
`, 'index.html'));
await writeFile('versions.json', JSON.stringify(versions, null, 1) + '\n');
console.log(`themed ${pages.length} pages, wrote index.html`);
