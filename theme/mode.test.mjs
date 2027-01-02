// Dark is the default and one switch in the top bar changes it, on every page, in a real browser.
// Needs playwright (npm i --no-save playwright). node build.js && node --test theme/mode.test.mjs   (SHOTS=dir for pictures, CHROME=path for your own Chrome)
import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import { chromium } from 'playwright';

const root = new URL('../', import.meta.url);
const pages = readdirSync(root).filter((f) => f.endsWith('.html'));
const url = (f) => new URL(f, root).href;
const mode = (page) => page.evaluate(() => {
    const [r, g, b] = getComputedStyle(document.body).backgroundColor.match(/\d+/g).map(Number);
    return r + g + b < 384 ? 'dark' : 'light';
});
const open = async (t, options = {}) => {
    const browser = await chromium.launch({ executablePath: process.env.CHROME });
    t.after(() => browser.close());
    const context = await browser.newContext(options);
    await context.route(/^https?:/, (r) => r.abort());   // no web fonts: the test must not need the network
    const page = await context.newPage();
    page.errors = [];
    page.on('pageerror', (e) => page.errors.push(e.message));
    return page;
};

test('the site has pages to check', () => assert(pages.length >= 19 && pages.includes('index.html')));

for (const colorScheme of ['light', 'dark']) {
    test(`computer set to ${colorScheme}: every page opens dark, and one switch turns it light for good`, async (t) => {
        const page = await open(t, { colorScheme });
        for (const f of pages) {
            await page.goto(url(f));
            assert.equal(await mode(page), 'dark', `${f}: first visit`);
            assert.equal(await page.locator('#themeBtn').count(), 0, `${f}: old button still there`);
            const button = page.getByRole('button', { name: 'Switch to light mode' });
            assert.equal(await button.count(), 1, `${f}: switches`);
            const box = await button.boundingBox();
            assert(box.width >= 40 && box.height >= 40, `${f}: switch is too small`);
            if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${f}-dark.png` });
            await button.click();
            assert.equal(await mode(page), 'light', `${f}: after a click`);
            await page.reload();
            assert.equal(await mode(page), 'light', `${f}: after a reload`);
            if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${f}-light.png` });
            await page.getByRole('button', { name: 'Switch to dark mode' }).focus();
            await page.keyboard.press('Enter');
            assert.equal(await mode(page), 'dark', `${f}: after the keyboard`);
        }
        assert.deepEqual(page.errors, []);
    });
}

test('the choice follows you to other pages, and to tabs that are already open', async (t) => {
    const page = await open(t);
    const other = await page.context().newPage();
    await other.goto(url('go.html'));
    await page.goto(url('index.html'));
    await page.getByRole('button', { name: 'Switch to light mode' }).click();
    await other.waitForFunction(() => document.documentElement.dataset.theme === 'light');
    await page.goto(url('rust.html'));
    assert.equal(await mode(page), 'light');
});

test('light is set before the page draws, so there is no flash', async (t) => {
    const page = await open(t);
    await page.goto(url('index.html'));
    await page.getByRole('button', { name: 'Switch to light mode' }).click();
    // Note the theme at the moment <body> first exists, before anything can be drawn.
    await page.addInitScript(() => new MutationObserver((_, o) => {
        if (document.body) { window.atBody = document.documentElement.dataset.theme; o.disconnect(); }
    }).observe(document, { childList: true, subtree: true }));
    for (const f of pages) { await page.goto(url(f)); assert.equal(await page.evaluate(() => window.atBody), 'light', f); }
});

test('without JavaScript every page is still dark', async (t) => {
    const page = await open(t, { javaScriptEnabled: false });
    for (const f of pages) { await page.goto(url(f)); assert.equal(await mode(page), 'dark', f); }
});

test('paper is always light, and the screen goes back to dark after printing', async (t) => {
    const page = await open(t);
    await page.goto(url('go.html'));
    await page.evaluate(() => dispatchEvent(new Event('beforeprint')));
    assert.equal(await mode(page), 'light');
    await page.evaluate(() => dispatchEvent(new Event('afterprint')));
    assert.equal(await mode(page), 'dark');
});

test('drawings are painted again when the mode changes', async (t) => {
    const page = await open(t);
    for (const f of ['systems-roadmap.html', 'enterprise-engineering-habits.html']) {
        await page.goto(url(f));
        const paint = () => page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() =>
            done([...document.querySelectorAll('canvas')].map((c) => c.toDataURL()))))));
        const dark = await paint();
        assert(dark.length > 0, `${f}: no canvas`);
        await page.getByRole('button', { name: 'Switch to light mode' }).click();
        const light = await paint();
        dark.forEach((d, i) => assert.notEqual(light[i], d, `${f}: canvas ${i} kept its old colours`));
        await page.getByRole('button', { name: 'Switch to dark mode' }).click();
    }
});
