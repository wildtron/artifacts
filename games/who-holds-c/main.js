// View only: draws the state and turns drags, clicks and keys into kernel actions.
(() => {
    const R = window.GAME_RULES, K = window.GAKernel(R), { C, X, cases, pow } = R;
    const $ = (id) => document.getElementById(id);
    const svg = $('plot'), NS = 'http://www.w3.org/2000/svg';
    const still = matchMedia('(prefers-reduced-motion: reduce)');
    const SIGHT = 6, TOP = 4, BOTTOM = -7, L = 46, Rm = 14, T = 14, B = 30;
    let W = 0, H = 0, shown = -1, revealed = false;

    // The x axis gives every step of the flag the same width, so small n stays easy to aim at.
    const index = (x) => { if (x >= X.at(-1)) return X.length - 1; const i = X.findIndex((v) => v > x); return i <= 0 ? 0 : i - 1 + (x - X[i - 1]) / (X[i] - X[i - 1]); };
    const xAt = (i) => { const a = Math.floor(i), b = Math.min(a + 1, X.length - 1); return X[a] + (X[b] - X[a]) * (i - a); };
    const px = (x) => L + index(x) / (X.length - 1) * (W - L - Rm);
    const py = (v) => T + (TOP - Math.max(-60, Math.min(60, v))) / (TOP - BOTTOM) * (H - T - B);   // off-board values are clipped, never flattened
    const el = (name, attrs, parent = svg) => { const e = document.createElementNS(NS, name); for (const k in attrs) e.setAttribute(k, attrs[k]); parent.append(e); return e; };
    const label = (text, attrs, parent) => { const e = el('text', attrs, parent); e.textContent = text; return e; };

    let parts;
    function board() {
        svg.textContent = '';
        W = svg.clientWidth; H = svg.clientHeight;
        svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
        for (let v = BOTTOM + 1; v < TOP; v += 2) { el('line', { class: 'grid', x1: L, x2: W - Rm, y1: py(v), y2: py(v) }); label(v >= -1 && v <= 2 ? String(10 ** v) : '10' + (v < 0 ? '⁻' : '') + String(Math.abs(v)).replace(/\d/g, (d) => '⁰¹²³⁴⁵⁶⁷⁸⁹'[d]), { x: L - 6, y: py(v) + 4, 'text-anchor': 'end' }); }
        const every = W < 600 ? 4 : 2;
        X.forEach((x, i) => { el('line', { class: 'grid', x1: px(x), x2: px(x), y1: T, y2: H - B }); if (i % every === 0) label(pow(x), { x: px(x), y: H - B + 16, 'text-anchor': 'middle' }); });
        label('n →', { x: W - Rm, y: H - 2, 'text-anchor': 'end' });
        label('f / g', { x: 4, y: 12 });
        el('rect', { x: L, y: T, width: W - Rm - L, height: H - T - B }, el('clipPath', { id: 'area' }));
        const curve = el('g', { 'clip-path': 'url(#area)' });
        const fog = el('rect', { id: 'fog', x: px(SIGHT), y: T, width: W - Rm - px(SIGHT), height: H - T - B });
        const fogText = label('fog: past 10⁶', { id: 'fog-text', x: (px(SIGHT) + W - Rm) / 2, y: T + 22, 'text-anchor': 'middle' });
        const ceil = el('g', { id: 'ceil', class: 'grab' });
        el('line', { class: 'hit', x1: L, x2: W - Rm, y1: 0, y2: 0 }, ceil);
        el('line', { x1: L, x2: W - Rm, y1: 0, y2: 0 }, ceil);
        const tag = el('rect', { x: L + 4, y: -12, height: 24, rx: 12, width: 120 }, ceil);
        const ceilText = label('', { x: L + 14, y: 5 }, ceil);
        const flag = el('g', { id: 'flag', class: 'grab' });
        const runner = el('circle', { id: 'runner', r: 7, display: 'none', 'clip-path': 'url(#area)' });
        parts = { curve, fog, fogText, ceil, tag, ceilText, flag, runner };
    }

    function trace(k) {
        const g = parts.curve; g.textContent = '';
        const pts = (fn) => Array.from({ length: 241 }, (_, i) => xAt(i / 240 * (X.length - 1))).map((x) => `${px(x).toFixed(1)},${py(fn(x)).toFixed(1)}`);
        if (k.lo) {
            const hi = pts(k.hi), lo = pts(k.lo);
            el('polygon', { class: 'band', points: [...hi, ...lo.reverse()].join(' ') }, g);
            // The ratio jumps about inside the band.
            const zig = Array.from({ length: 90 }, (_, i) => { const x = xAt(i / 89 * (X.length - 1)); return `${px(x)},${py(i % 2 ? k.hi(x) : k.lo(x))}`; });
            el('polyline', { class: 'curve', points: zig.join(' '), opacity: .7 }, g);
        } else el('polyline', { class: 'curve', points: pts(k.hi).join(' ') }, g);
    }

    function render() {
        const S = K.S, k = cases[S.i], ids = new Set(K.api.legalActions().map((a) => a.id));
        const status = K.api.status();
        if (shown !== S.i) { shown = S.i; revealed = false; trace(k); }
        $('case').textContent = `Claim ${S.i + 1} of ${cases.length}`;
        $('lives').textContent = '♥'.repeat(S.lives) + '♡'.repeat(5 - S.lives);
        $('lives').setAttribute('aria-label', `${S.lives} lives left`);
        $('claim').textContent = `${k.f}  =  ${k.claim}(${k.g})`;

        const yours = [...ids].some((i) => i.startsWith('set-c-')) || (S.stage === 'done' && k.claim === 'O' && k.truth);
        const theirs = S.stage !== 'call' && !yours;
        $('who').textContent = S.stage === 'call' ? 'True or false?' : S.stage === 'done' ? '' :
            yours && k.truth ? 'There exists a c: you hold it. Set c and n₀.' :
            yours ? 'Now you are the challenger: pick a c that no n₀ can satisfy.' :
            k.truth ? `For every c: the Skeptic holds it (challenge ${S.round + 1} of ${k.challenges.length}). Move your n₀.` :
            'The Skeptic offers c and n₀. Move your probe to an n where the ratio breaks through.';
        $('who').className = S.stage === 'call' || S.stage === 'done' ? '' : yours ? 'you' : 'them';
        $('said').textContent = S.stage === 'done' ? `${S.said} ${k.why}` : S.said;

        const dialUp = S.stage === 'call';
        parts.ceil.style.display = parts.flag.style.display = dialUp ? 'none' : '';
        parts.ceil.style.setProperty('--c', theirs ? 'var(--them)' : 'var(--you)');
        parts.ceil.style.transform = `translateY(${py(Math.log10(C[S.c]))}px)`;
        parts.ceilText.textContent = `${theirs ? '☹ Skeptic’s' : 'your'} c = ${C[S.c]}`;
        parts.tag.setAttribute('width', parts.ceilText.getComputedTextLength() + 20);
        parts.ceil.classList.toggle('grab', yours);

        const flagless = !k.truth && k.claim === 'o';
        if (flagless) parts.flag.style.display = 'none';
        parts.flag.textContent = '';
        const fx = px(X[S.x]);
        el('line', { class: 'hit', x1: fx, x2: fx, y1: T, y2: H - B }, parts.flag);
        el('line', { x1: fx, x2: fx, y1: T, y2: H - B }, parts.flag);
        el('path', { d: `M${fx} ${H - B - 46}l26 10-26 10z` }, parts.flag);
        label(`${k.truth ? 'n₀' : 'probe n'} = ${pow(X[S.x])}`, { x: fx + (fx > W - 120 ? -6 : 6), y: H - B - 8, 'text-anchor': fx > W - 120 ? 'end' : 'start' }, parts.flag);

        const open = revealed || S.stage === 'done' || status !== 'playing';
        parts.fog.style.opacity = open ? 0 : 1; parts.fogText.style.display = open ? 'none' : '';

        // Buttons: the same moves as dragging, for keyboard, touch and screen readers.
        const bar = $('bar'), focused = document.activeElement?.dataset?.key;
        bar.textContent = '';
        const button = (key, text, fn, primary, off) => { const b = document.createElement('button'); b.type = 'button'; b.dataset.key = key; b.textContent = text; b.disabled = !!off; if (primary) b.className = 'main'; b.onclick = fn; bar.append(b); };
        if (S.stage === 'call') { button('T', 'True', () => act('call-true'), true); button('F', 'False', () => act('call-false'), true); }
        else if (S.stage === 'done') button('Enter', S.won === cases.length ? 'Finish' : 'Next claim', () => act('next'), true);
        else {
            if (yours) { button('ArrowDown', 'c ▼', () => nudge('c', -1), false, S.c === 0); button('ArrowUp', 'c ▲', () => nudge('c', 1), false, S.c === C.length - 1); }
            if (!flagless) { button('ArrowLeft', '◀ n', () => nudge('x', -1), false, !ids.has(`set-x-${S.x - 1}`)); button('ArrowRight', 'n ▶', () => nudge('x', 1), false, !ids.has(`set-x-${S.x + 1}`)); }
            button('Enter', k.truth ? 'Run' : flagless ? 'Challenge the Skeptic' : 'Test the probe', () => act('run'), true);
        }
        if (focused) bar.querySelector(`[data-key="${focused}"]:not(:disabled)`)?.focus();

        const cover = $('cover');
        if (status !== 'playing') {
            cover.hidden = false;
            $('cover-title').textContent = status === 'won' ? 'You hold c now.' : 'Out of lives.';
            $('cover-text').innerHTML = `<p>${status === 'won' ? `All ten claims settled with ${S.lives} of 5 lives.` : `You settled ${S.won} of ${cases.length}. ${S.said}`}</p><p><b>Big O</b>: one c and one n₀ are enough. <b>Little o</b>: every c needs its own n₀, and the ratio must go to 0.</p>`;
            $('start').textContent = 'Play again'; $('start').setAttribute('data-ga-restart', ''); $('start').focus();
        }
    }

    // A dot runs along the ratio from n0 outwards: the "run it and see" moment.
    let anim = 0;
    function sweep(ok, k, from, to) {
        cancelAnimationFrame(anim);
        if (still.matches) return;
        const a = index(from), b = index(to), t0 = performance.now();
        const tick = (now) => {
            const p = Math.max(0, Math.min(1, (now - t0) / 800)), x = xAt(a + (b - a) * p);
            const dot = parts.runner;                       // the board may have been redrawn since the last frame
            dot.removeAttribute('display'); dot.setAttribute('class', ok ? '' : 'bad');
            dot.setAttribute('cx', px(x)); dot.setAttribute('cy', py(k.hi(x)));
            if (p < 1) anim = requestAnimationFrame(tick); else setTimeout(() => parts.runner.setAttribute('display', 'none'), 500);
        };
        anim = requestAnimationFrame(tick);
    }

    function act(id) {
        const S = K.S, k = cases[S.i];
        if (id === 'run') {
            const { ok } = R.check(S), from = k.truth ? X[S.x] : 0, to = k.truth ? X.at(-1) : X[S.x];
            if (K.api.step(id)) { revealed = true; render(); sweep(ok, k, from, to); }
        } else K.api.step(id);
    }
    const nudge = (what, by) => act(`set-${what}-${K.S[what] + by}`);
    K.on(() => { if (parts) render(); });

    // Dragging snaps to the next allowed value.
    let drag = null;
    const near = (list, v) => list.reduce((best, item, i) => Math.abs(item - v) < Math.abs(list[best] - v) ? i : best, 0);
    function move(e) {
        if (!drag) return;
        const box = svg.getBoundingClientRect();
        const i = drag === 'c' ? near(C.map((c) => py(Math.log10(c))), e.clientY - box.top) : near(X.map(px), e.clientX - box.left);
        if (i !== K.S[drag]) act(`set-${drag}-${i}`);
    }
    svg.addEventListener('pointerdown', (e) => {
        drag = e.target.closest('#ceil') ? 'c' : e.target.closest('#flag') ? 'x' : null;
        if (drag) { svg.setPointerCapture(e.pointerId); move(e); }
    });
    svg.addEventListener('pointermove', move);
    addEventListener('pointerup', () => { drag = null; });

    addEventListener('keydown', (e) => {
        if (!$('cover').hidden) return;
        const key = e.key.length === 1 ? e.key.toUpperCase() : e.key;
        if (key === 'Enter' && e.target.closest('button')) return;   // the button handles it
        const b = $('bar').querySelector(`[data-key="${key}"]`);
        if (b) { e.preventDefault(); b.click(); }
    });
    $('start').onclick = () => {
        if (K.api.status() !== 'playing') { shown = -1; K.api.reset(1); }
        $('cover').hidden = true;
        $('start').removeAttribute('data-ga-restart');
        render();
        $('bar').querySelector('button')?.focus();
    };
    // The text around the board changes height, so follow the board's real size.
    new ResizeObserver(() => { if (svg.clientWidth !== W || svg.clientHeight !== H) { board(); trace(cases[K.S.i]); render(); } }).observe(svg);

    K.api.reset(1);
    board(); render();
    window.__GA__ = K.api;
})();
