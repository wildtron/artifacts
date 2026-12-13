// Pure rules: no DOM. x is log10(n), so the flag can sit at n = 10^60. Ratios are log10(f/g).
// Each case: claim (O or o), whether it is true, the ratio to draw, and sup(x) = largest ratio for all n >= 10^x.
(() => {
    const C = [1e-6, 0.001, 0.05, 0.5, 1, 2, 3, 4, 5, 10, 100, 1000];
    const X = [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 18, 20, 25, 30, 40, 60];
    const lg = Math.log10, LG2 = Math.log2(10);
    const linear = (x) => lg(3 + 5 / 10 ** x);
    const wave = () => lg(3);
    const nlogn = (x) => 2 - lg(Math.max(x, 1e-9) * LG2);
    const poly = (x) => 10 * lg(Math.max(x, 1e-9) * LG2) - x;
    const PEAK = 10 / Math.LN10;                       // (log n)^10 / n is largest at ln n = 10

    const cases = [
        { fn: 'linear', f: '3n + 5', g: 'n', claim: 'O', truth: true, hi: linear, sup: linear,
          why: 'One c was enough (c = 4, say). "There exists a c" asks for nothing more. The ratio tends to 3, so any c above 3 works.' },
        { fn: 'linear', f: '3n + 5', g: 'n', claim: 'o', truth: false, hi: linear, sup: linear, breaks: (c) => c <= 3,
          why: 'The ratio never drops to 3 or below, so c = 3 has no n₀ at all. One bad c kills a little-o claim: 3n + 5 is Θ(n), not o(n).' },
        { fn: 'square', f: 'n', g: 'n²', claim: 'o', truth: true, hi: (x) => -x, sup: (x) => -x, challenges: [0.5, 0.001, 1e-6],
          why: 'Every c the Skeptic picked, you answered with a later n₀ (any n₀ above 1/c). That is "for every c": the ratio goes to 0.' },
        { fn: 'grow', f: 'n²', g: 'n', claim: 'O', truth: false, hi: (x) => x, sup: () => Infinity, rival: { c: 11, x: 1 },
          why: 'You beat c = 1000. The same works for every c and n₀: take n larger than both c and n₀. The ratio is n, so it passes any ceiling.' },
        { fn: 'hundred', f: '100n', g: 'n²', claim: 'O', truth: true, hi: (x) => 2 - x, sup: (x) => 2 - x,
          why: 'A big constant in front does not matter: choose c = 100 early, or c = 1 later. It is even o(n²).' },
        { fn: 'wave', f: 'n(2 + sin n)', g: 'n', claim: 'O', truth: true, hi: wave, lo: () => 0, sup: wave,
          why: 'The ratio has no limit, it wobbles between 1 and 3 for ever. O needs only a ceiling, and 3 is one. The limit test fails here; the definition does not.' },
        { fn: 'wave', f: 'n(2 + sin n)', g: 'n', claim: 'o', truth: false, hi: wave, lo: () => 0, sup: wave, breaks: (c) => c < 3,
          why: 'The ratio comes back above your c again and again, so no n₀ escapes it. Little-o needs the ratio to stay under every c, not just to dip under it.' },
        { fn: 'nlogn', f: '100n', g: 'n log n', claim: 'o', truth: true, hi: nlogn, sup: nlogn, challenges: [5, 2, 1],
          why: 'In sight the ratio stayed above 5, yet it is 100 / log₂n and goes to 0. The n₀ are astronomical (2¹⁰⁰ for c = 1), and they still count.' },
        { fn: 'polylog', f: '(log₂ n)¹⁰', g: 'n', claim: 'o', truth: true, hi: poly, sup: (x) => poly(Math.max(x, PEAK)), challenges: [1, 0.001, 1e-6],
          why: 'It towered over n until n passed 10¹⁷, then fell for good. Every power of a logarithm is o(n).' },
        { fn: 'parity', f: 'n² (n odd) or n (n even)', g: 'n^1.5', claim: 'O', truth: false, hi: (x) => x / 2, lo: (x) => -x / 2,
          sup: () => Infinity, rival: { c: 10, x: 1 },
          why: 'On even n the ratio goes to 0, on odd n it grows without limit. So f is not O(g), and not Ω(g) either: the two cannot be compared.' },
    ];

    const prepare = (S) => {
        const c = cases[S.i];
        S.round = 0; S.x = 0; S.c = c.truth ? 4 : 7;               // flag at n = 1; dial at 1 to prove, 4 to break
        if (c.truth && c.challenges) S.c = C.indexOf(c.challenges[0]);
        if (!c.truth && c.rival) { S.c = c.rival.c; S.x = c.rival.x; }
    };
    // Does the current c and n0 (or probe) win the move? ok, and a sentence for the player.
    function check(S) {
        const k = cases[S.i], c = C[S.c], x = X[S.x], top = k.sup(x), L = lg(c);
        if (k.truth) {
            const wins = (v) => (k.claim === 'O' ? v <= L + 1e-12 : v < L - 1e-12);
            const ok = wins(top);
            // Against "for every c" the flag must be the first mark that works, so each smaller c needs a new one.
            if (ok && k.challenges && S.x > 0 && wins(k.sup(X[S.x - 1]))) return { ok: false, late: true, text: `That n₀ holds, but an earlier mark also works for c = ${c}. Find the first one: n₀ depends on c.` };
            return { ok, text: ok ? `From n = ${pow(x)} on, the ratio stays under ${c}.` : `Past your flag the ratio still reaches ${fmt(top)}, ${k.claim === 'O' ? 'above' : 'not below'} c = ${c}.` };
        }
        if (k.claim === 'O') {                                     // a probe at or beyond the rival's n0
            const ok = x >= X[k.rival.x] && k.hi(x) > L + 1e-12;
            return { ok, text: ok ? `At n = ${pow(x)} the ratio is ${fmt(k.hi(x))}: through the ceiling.` : `At n = ${pow(x)} the ratio is only ${fmt(k.hi(x))}, not above c = ${c}.` };
        }
        const ok = k.breaks(c);                                    // is there a c that no n0 can satisfy?
        return { ok, text: ok ? `The ratio reaches ${c} however far the Skeptic moves the flag.` : `The Skeptic plants a flag far out: beyond it the ratio stays under ${c}.` };
    }
    const sup = (v) => String(v).replace(/[-\d.]/g, (d) => (d === '-' ? '⁻' : d === '.' ? '·' : '⁰¹²³⁴⁵⁶⁷⁸⁹'[d]));
    const pow = (x) => (x === 0 ? '1' : x === 1 ? '10' : '10' + sup(x));
    const fmt = (v) => (v > 4 || v < -3 ? '10' + sup(Math.round(v)) : String(+(10 ** v).toPrecision(3)));

    const dials = (S, k) => {
        const out = [];
        const flag = k.truth || k.claim === 'O';                  // breaking a little-o claim has no flag
        const dial = (k.truth && k.claim === 'O') || (!k.truth && k.claim === 'o');   // who holds c
        if (dial) C.forEach((_, i) => { if (i !== S.c) out.push({ id: `set-c-${i}` }); });
        if (flag) X.forEach((_, i) => { if (i !== S.x && (k.truth || i >= k.rival.x)) out.push({ id: `set-x-${i}` }); });
        out.push({ id: 'run' });
        return out;
    };

    window.GAME_RULES = {
        C, X, cases, check, pow,
        init() { const S = { i: 0, lives: 5, stage: 'call', said: '', won: 0 }; prepare(S); return S; },
        actions(S) {
            if (S.stage === 'call') return [{ id: 'call-true' }, { id: 'call-false' }];
            if (S.stage === 'done') return [{ id: 'next' }];
            return dials(S, cases[S.i]);
        },
        apply(S, a) {
            const k = cases[S.i];
            if (S.stage === 'call') {
                if ((a.id === 'call-true') === k.truth) {
                    S.stage = k.truth ? 'prove' : 'break';
                    S.said = k.truth ? 'Right. Now prove it.' : 'Right, it is false. Now break it.';
                } else { S.lives -= 1; S.said = 'Wrong call. Think about where the ratio ends up, beyond what you can see.'; }
            } else if (a.id === 'next') {
                S.i += 1; S.said = ''; S.stage = 'call'; prepare(S);
            } else if (a.id === 'run') {
                const r = check(S);
                S.said = r.text;
                if (!r.ok) { if (!r.late) S.lives -= 1; return; }
                if (k.truth && k.challenges && S.round < k.challenges.length - 1) {
                    S.round += 1; S.c = C.indexOf(k.challenges[S.round]);
                    S.said = `${r.text} The Skeptic lowers c to ${C[S.c]}.`;
                } else { S.won += 1; S.stage = 'done'; }
            } else {
                const [, what, i] = a.id.split('-');
                S[what] = +i;
            }
        },
        status(S) { return S.lives <= 0 ? 'lost' : S.won >= cases.length ? 'won' : 'playing'; },
        progress(S) { return S.won / cases.length; },
    };
})();
