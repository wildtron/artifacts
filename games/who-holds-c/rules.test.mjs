// node --test games/who-holds-c/rules.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';

const ctx = createContext({ window: {} });
for (const f of ['ga-kernel.js', 'rules.js']) runInContext(readFileSync(new URL(f, import.meta.url), 'utf8'), ctx);
const { GAKernel, GAME_RULES: R } = ctx.window;
const game = () => { const K = GAKernel(R); K.api.reset(1); return K; };
const lg = Math.log10;

// The real functions, written again from scratch, to check the game's shortcuts against.
const real = {
    linear: (n) => (3 * n + 5) / n, square: (n) => n / n ** 2, grow: (n) => n ** 2 / n, hundred: (n) => 100 * n / n ** 2,
    wave: (n) => n * (2 + Math.sin(n)) / n, nlogn: (n) => 100 * n / (n * Math.log2(n)), polylog: (n) => Math.log2(n) ** 10 / n,
    parity: (n) => (n % 2 ? n ** 2 : n) / n ** 1.5,
};

test('each case: the envelope is the real largest ratio from n0 on', () => {
    for (const c of R.cases) {
        const f = real[c.fn];
        for (const x of R.X.filter((v) => v >= 1 && v <= 5)) {
            let seen = -Infinity;
            for (let n = 10 ** x; n <= 2e6; n = n < 10 ** x + 3000 ? n + 1 : Math.ceil(n * 1.01)) seen = Math.max(seen, lg(f(n)), lg(f(n + 1)));
            const sup = c.sup(x);
            if (Number.isFinite(sup)) assert.ok(seen <= sup + 1e-9 && seen > sup - 0.02, `${c.fn} at x=${x}: seen ${seen} vs sup ${sup}`);
            else assert.ok(f(1e6 + 1) > 100 * f(11), `${c.fn} should keep growing`);
        }
    }
});

test('each case: the truth of the claim matches the limit of the ratio', () => {
    for (const c of R.cases) {
        const far = c.sup(60);                     // log10 of the largest ratio beyond n = 10^60
        const truth = c.claim === 'O' ? Number.isFinite(far) : far < -1.5 || c.fn === 'nlogn';
        assert.equal(c.truth, truth, `${c.fn} ${c.claim}`);
    }
});

// Plays the right move at every step, using only ladder values.
function move(K) {
    const S = K.S, c = R.cases[S.i];
    if (S.stage === 'call') return c.truth ? 'call-true' : 'call-false';
    if (S.stage === 'done') return 'next';
    const acts = K.api.legalActions().map((a) => a.id);
    const good = (x, k) => R.check({ ...S, x, c: k }).ok;
    for (const id of acts) {
        const m = /^set-(c|x)-(\d+)$/.exec(id);
        if (!m) continue;
        const k = m[1] === 'c' ? +m[2] : S.c, x = m[1] === 'x' ? +m[2] : S.x;
        if (!good(S.x, S.c) && good(x, k)) return id;
    }
    if (good(S.x, S.c)) return 'run';
    for (const id of acts) if (id.startsWith('set-c-')) { const k = +id.slice(6); if (R.X.some((_, x) => good(x, k)) && k !== S.c) return id; }
    throw new Error(`stuck on case ${S.i} ${JSON.stringify(S)}`);
}

test('a player who knows the maths clears all cases without losing a life', () => {
    const K = game();
    let steps = 0;
    while (K.api.status() === 'playing' && steps < 300) { assert.ok(K.api.step(move(K))); steps++; }
    assert.equal(K.api.status(), 'won');
    assert.equal(K.S.lives, 5);
    assert.ok(steps >= 20, `only ${steps} moves`);
});

test('a wrong call costs a life and does not move on', () => {
    const K = game();
    K.api.step('call-false');
    assert.deepEqual([K.S.lives, K.S.stage, K.S.i], [4, 'call', 0]);
});

test('little o: one flag does not answer a smaller c', () => {
    const K = game();
    const at = R.cases.findIndex((c) => c.claim === 'o' && c.truth);
    while (K.S.i < at || K.S.stage === 'call') K.api.step(move(K));
    K.api.step(move(K));                          // place the flag for the first c
    while (K.S.stage === 'prove' && K.S.round === 0) K.api.step(move(K));
    assert.equal(K.S.round, 1);
    assert.equal(R.check(K.S).ok, false, 'the old flag must not satisfy the new, smaller c');
});

test('five mistakes end the game', () => {
    const K = game();
    for (let i = 0; i < 5; i++) K.api.step('call-false');
    assert.equal(K.api.status(), 'lost');
    assert.equal(K.api.legalActions().length, 0);
});

test('no prove or break step is already won before the player moves', () => {
    const K = game();
    for (let steps = 0; K.api.status() === 'playing' && steps < 300; steps++) {
        const before = K.S.stage;
        K.api.step(move(K));
        if (before === 'call' && K.S.stage !== 'call') assert.equal(R.check(K.S).ok, false, `claim ${K.S.i + 1} is free`);
    }
});

test('little o: a far flag cannot answer every c at once, and trying costs no life', () => {
    const K = game();
    const at = R.cases.findIndex((c) => c.claim === 'o' && c.truth);
    while (K.S.i < at || K.S.stage === 'call') K.api.step(move(K));
    K.api.step(`set-x-${R.X.length - 1}`);
    K.api.step('run');
    assert.deepEqual([K.S.lives, K.S.round, K.S.stage], [5, 0, 'prove']);
    assert.match(K.S.said, /earlier/);
});
