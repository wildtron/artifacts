// An open page reloads itself when a newer version is out, and keeps your place. In a real browser, on a small local server.
// Needs playwright, like mode.test.mjs. node build.js && CHROME=$(which google-chrome-stable) node --test theme/fresh.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const root = new URL('../', import.meta.url);
const open = async (t, file) => {
    const site = { version: null, page: null, loads: 0, down: false };   // version/page: what the server now says is newest
    const real = JSON.parse(await readFile(new URL('versions.json', root), 'utf8'));
    const server = createServer(async (q, a) => {
        const name = new URL(q.url, 'http://x').pathname.slice(1) || 'index.html';
        if (name === 'versions.json') {
            if (site.down) return a.writeHead(200, { 'content-type': 'text/html' }).end('<h1>Log in</h1>');
            return a.end(JSON.stringify(site.version ? { ...real, [file]: site.version } : real));
        }
        try {
            let s = await readFile(new URL(name, root), 'utf8');
            if (name === file) { site.loads++; if (site.page) s = site.page(s); }
            a.writeHead(200, { 'content-type': 'text/html' }).end(s);
        } catch { a.writeHead(404).end(); }
    }).listen(0, '127.0.0.1');
    await new Promise((r) => server.once('listening', r));
    const browser = await chromium.launch({ executablePath: process.env.CHROME });
    t.after(async () => { await browser.close(); server.close(); server.closeAllConnections(); });
    const page = await browser.newPage();
    page.errors = [];
    page.on('pageerror', (e) => page.errors.push(e.message));
    await page.goto(`http://127.0.0.1:${server.address().port}/${file === 'index.html' ? '' : file}`);
    // A new version: the server sends changed text, and the page's own version with it.
    site.publish = (v, change = (s) => s) => { site.version = v; site.page = (s) => change(s).replace(`data-version="${real[file]}"`, `data-version="${v}"`); };
    site.look = async () => { await page.evaluate(() => dispatchEvent(new Event('focus'))).catch(() => {}); await page.waitForTimeout(600); };
    return { site, page };
};

test('nothing new: the page stays', async (t) => {
    const { site, page } = await open(t, 'rust.html');
    await site.look();
    assert.equal(site.loads, 1);
    assert.deepEqual(page.errors, []);
});

for (const file of ['index.html', 'tower-adventure.html']) {
    test(`${file}: a new version shows up by itself, once`, async (t) => {
        const { site, page } = await open(t, file);
        site.publish('new1', (s) => s.replace(/<h1>[^<]*/, '<h1>Brand new'));
        await site.look(); await site.look();
        assert.equal(await page.locator('h1').first().textContent(), 'Brand new');
        assert.equal(site.loads, 2);
        assert.deepEqual(page.errors, []);
    });
}

test('you keep your place: open sections and scroll, even when text was added above', async (t) => {
    const { site, page } = await open(t, 'tower-adventure.html');
    await page.evaluate(() => { document.querySelector('#s0').open = false; document.querySelector('#s3').open = true; });
    const step = page.locator('#s3 h4').nth(4);
    await step.evaluate((e) => { e.scrollIntoView(); scrollBy(0, -100); });
    const top = () => step.evaluate((e) => Math.round(e.getBoundingClientRect().top));
    const was = await top();
    site.publish('new2', (s) => s.replace('<section id="how">', '<section id="how"><p style="height:700px">New text</p>'));
    await site.look();
    assert.equal(site.loads, 2);
    assert.equal(await page.evaluate(() => document.querySelector('#s0').open), false);
    assert(Math.abs(await top() - was) <= 2, `moved from ${was} to ${await top()}`);
});

test('no endless reloads when an old copy keeps coming back', async (t) => {
    const { site } = await open(t, 'rust.html');
    site.version = 'never-arrives';
    await site.look(); await site.look(); await site.look();
    assert.equal(site.loads, 2);
});

test('not while you have text selected or are typing', async (t) => {
    const { site, page } = await open(t, 'rust.html');
    await page.evaluate(() => getSelection().selectAllChildren(document.querySelector('h1')));
    site.publish('new3');
    await site.look();
    assert.equal(site.loads, 1);
    await page.evaluate(() => getSelection().removeAllRanges());
    await site.look();
    assert.equal(site.loads, 2);
});

test('logged out or offline: the page stays and nothing breaks', async (t) => {
    const { site, page } = await open(t, 'rust.html');
    site.down = true;
    await site.look();
    assert.equal(site.loads, 1);
    assert.deepEqual(page.errors, []);
});
