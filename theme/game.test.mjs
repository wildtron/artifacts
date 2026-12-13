// node --test theme/game.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const ctx = {};
runInNewContext(readFileSync(new URL('game.js', import.meta.url), 'utf8'), ctx);
const { merge, stats, streak, level } = ctx.Game;
const box = (id, on, pts = 10) => ({ id, on, pts });

test('levels: 0, 100, 300, 600 XP start levels 1 to 4', () => {
    assert.deepEqual([0, 99, 100, 299, 300, 600].map(level), [1, 1, 2, 2, 3, 4]);
});

test('XP follows what is ticked now: ticking twice or unticking cannot farm it', () => {
    let p = merge(undefined, [box('a', true, 30), box('b', false)]);
    p = merge(p, [box('a', true, 30), box('b', false)]);
    assert.equal(stats({ pages: { x: p } }, '2026-12-13').xp, 30);
    p = merge(p, [box('a', false, 30), box('b', false)]);
    assert.equal(stats({ pages: { x: p } }, '2026-12-13').xp, 0);
});

test('a filtered view keeps the ticks it does not show', () => {
    let p = merge(undefined, [box('a', true), box('b', true)]);
    p = merge(p, [box('b', true)]);
    assert.equal(Object.keys(p.done).length, 2);
    assert.equal(Object.keys(p.seen).length, 2);
});

test('streak: consecutive days ending today or yesterday', () => {
    const days = ['2026-11-28', '2026-11-30', '2026-12-01'];
    assert.equal(streak(days, '2026-12-01'), 2);
    assert.equal(streak(days, '2026-12-02'), 2);
    assert.equal(streak(days, '2026-12-03'), 0);
    assert.equal(streak(['2026-11-30', '2026-12-01'], '2026-12-01'), 2);   // across a month end
});

test('badges', () => {
    const p = merge(undefined, [box('a', true)], 0);
    const earned = stats({ pages: { x: p } }, '2026-12-13').badges.filter((b) => b.got).map((b) => b.name);
    assert.deepEqual([...earned], ['First step', 'Page cleared']);
});
