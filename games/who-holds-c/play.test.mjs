// Plays the whole game in a real browser with mouse and keys. Needs playwright (npm i --no-save playwright).
// node --test games/who-holds-c/play.test.mjs   (SHOTS=dir for pictures)
import test from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const URL_ = new URL('index.html', import.meta.url).href;
const shot = (page, name) => process.env.SHOTS && page.screenshot({ path: `${process.env.SHOTS}/${name}.png` });

// The right next key, worked out from the page's own rules.
const nextKey = () => {
    const R = window.GAME_RULES, S = window.__GA__.state(), k = R.cases[S.i];
    if (S.stage === 'call') return k.truth ? 't' : 'f';
    if (S.stage === 'done') return 'Enter';
    const flag = k.truth || k.claim === 'O', dial = (k.truth && k.claim === 'O') || (!k.truth && k.claim === 'o');
    const goals = [];
    R.C.forEach((_, c) => R.X.forEach((_, x) => {
        if ((!dial && c !== S.c) || (!flag && x !== S.x) || (!k.truth && flag && x < k.rival.x)) return;
        if (R.check({ ...S, c, x }).ok) goals.push({ c, x, d: Math.abs(c - S.c) + Math.abs(x - S.x) });
    }));
    const g = goals.sort((a, b) => a.d - b.d)[0];
    return g.d === 0 ? 'Enter' : g.c !== S.c ? (g.c > S.c ? 'ArrowUp' : 'ArrowDown') : g.x > S.x ? 'ArrowRight' : 'ArrowLeft';
};

for (const [name, viewport] of [['desktop', { width: 1280, height: 800 }], ['phone', { width: 390, height: 844 }]]) {
    test(`${name}: the whole game can be won, with no errors and nothing cut off`, async (t) => {
        const browser = await chromium.launch();
        t.after(() => browser.close());
        const page = await browser.newPage({ viewport, hasTouch: name === 'phone' });
        const errors = [];
        page.on('pageerror', (e) => errors.push(e.message));
        page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
        await page.goto(URL_);
        await shot(page, `${name}-start`);
        await page.click('#start');
        await shot(page, `${name}-call`);

        // Claim 1 by hand: drag the ceiling and the flag.
        await page.click('[data-key="T"]');
        const drag = async (selector, dx, dy) => {
            const b = await page.locator(selector).boundingBox();
            const x = b.x + b.width / 2, y = b.y + b.height / 2;
            await page.mouse.move(x, y); await page.mouse.down(); await page.mouse.move(x + dx, y + dy, { steps: 6 }); await page.mouse.up();
        };
        const before = await page.evaluate(() => window.__GA__.state());
        await page.waitForTimeout(600);
        await drag('#ceil line:not(.hit)', 0, -60);
        await drag('#flag line:not(.hit)', 90, 0);
        const after = await page.evaluate(() => window.__GA__.state());
        assert.ok(after.c > before.c, 'dragging up raises c');
        assert.ok(after.x > before.x, 'dragging right moves the flag');

        const pictured = new Set();
        for (let i = 0; i < 600; i++) {
            const s = await page.evaluate(() => ({ ...window.__GA__.state(), status: window.__GA__.status() }));
            if (s.status !== 'playing') break;
            const key = await page.evaluate(nextKey);
            const tag = `${name}-claim${s.i + 1}-${s.stage}`;
            if (!pictured.has(tag) && [2, 3, 7, 8, 9].includes(s.i) && s.stage !== 'call') { pictured.add(tag); await page.waitForTimeout(1500); await shot(page, tag); }
            await page.keyboard.press(key);
        }
        const end = await page.evaluate(() => ({ status: window.__GA__.status(), lives: window.__GA__.state().lives }));
        assert.deepEqual(end, { status: 'won', lives: 5 });
        await shot(page, `${name}-end`);
        await page.click('#start');
        assert.equal(await page.evaluate(() => window.__GA__.state().i), 0, 'Play again restarts');
        const size = await page.evaluate(() => ({ w: document.documentElement.scrollWidth, h: document.documentElement.scrollHeight }));
        assert.ok(size.w <= viewport.width && size.h <= viewport.height, `page scrolls: ${JSON.stringify(size)}`);
        assert.deepEqual(errors, []);

    });
}

test('losing: five wrong calls show the end screen, and Play again gives five lives back', async (t) => {
    const browser = await chromium.launch();
    t.after(() => browser.close());
    const page = await browser.newPage();
    await page.goto(URL_);
    await page.click('#start');
    for (let i = 0; i < 5; i++) await page.keyboard.press('f');
    assert.equal(await page.textContent('#cover-title'), 'Out of lives.');
    await shot(page, 'desktop-lost');
    await page.click('#start');
    assert.equal(await page.evaluate(() => window.__GA__.state().lives), 5);
    assert.equal(await page.isVisible('#cover'), false);
});
