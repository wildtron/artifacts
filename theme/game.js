// XP, levels, streak and badges for every page. It only reads the checkboxes each page already has
// and keeps its own tally in localStorage 'game'; the pages keep saving their ticks as before.
(function (root) {
    'use strict';
    const PTS = { beginner: 10, intermediate: 20, hard: 30 };

    // Page tally: done = ticked id -> points, seen = every id ever shown. Ids not on screen (a filtered list) are kept.
    function merge(page, boxes, sections = (page && page.sections) || 0) {
        const done = { ...(page && page.done) }, seen = { ...(page && page.seen) };
        for (const b of boxes) {
            seen[b.id] = 1;
            if (b.on) done[b.id] = b.pts; else delete done[b.id];
        }
        return { done, seen, sections };
    }
    const level = (xp) => Math.floor((1 + Math.sqrt(1 + xp / 12.5)) / 2);
    const floorXp = (l) => 50 * l * (l - 1);
    const dayBefore = (d) => new Date(Date.parse(d + 'T00:00:00Z') - 864e5).toISOString().slice(0, 10);
    function streak(days, today) {
        const has = new Set(days);
        let d = has.has(today) ? today : dayBefore(today), n = 0;
        while (has.has(d)) { n++; d = dayBefore(d); }
        return n;
    }
    function stats(store, today) {
        const pages = Object.values(store.pages || {});
        let xp = 0, ticks = 0, sections = 0, started = 0, cleared = 0;
        for (const p of pages) {
            const got = Object.values(p.done);
            xp += got.reduce((a, b) => a + b, 0);
            ticks += got.length;
            sections += p.sections || 0;
            if (got.length) started++;
            if (got.length && got.length >= Object.keys(p.seen).length) cleared++;
        }
        const run = streak(store.days || [], today);
        const badges = [
            ['First step', 'Tick your first item', ticks >= 1],
            ['Ten down', '10 items', ticks >= 10],
            ['Fifty', '50 items', ticks >= 50],
            ['Century', '100 items', ticks >= 100],
            ['On a roll', '3 days in a row', run >= 3],
            ['Full week', '7 days in a row', run >= 7],
            ['Explorer', 'Ticks on 3 different guides', started >= 3],
            ['Chapter closed', 'Every item in one section', sections >= 1],
            ['Page cleared', 'Every item on one page', cleared >= 1],
        ].map(([name, how, got]) => ({ name, how, got }));
        const l = level(xp);
        return { xp, ticks, level: l, into: xp - floorXp(l), span: floorXp(l + 1) - floorXp(l), streak: run, badges };
    }
    root.Game = { merge, stats, streak, level };
    if (typeof document === 'undefined') return;

    // --- page side ---
    const KEY = 'game';
    const me = document.getElementById('md3-game').dataset.page;   // set by build.js
    const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } };
    const save = (s) => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private mode: XP lasts until reload */ } };
    const today = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
    const boxes = () => [...document.querySelectorAll('input[type=checkbox]')];
    let last = null;

    const hud = document.createElement('details');
    hud.className = 'xp';
    hud.innerHTML = '<summary></summary><div class="xp-panel"><div class="xp-bar"><span></span></div><p class="xp-next"></p><ul></ul></div>';
    const toast = document.createElement('div');
    toast.className = 'xp-toast';
    toast.setAttribute('role', 'status');

    function paint(store) {
        const s = stats(store, today());
        hud.querySelector('summary').textContent = `Lv ${s.level} · ${s.xp} XP` + (s.streak ? ` · 🔥 ${s.streak}` : '');
        hud.querySelector('.xp-bar span').style.width = (100 * s.into / s.span) + '%';
        hud.querySelector('.xp-next').textContent = `${s.span - s.into} XP to level ${s.level + 1}`;
        hud.querySelector('ul').innerHTML = s.badges.map((b) => `<li class="${b.got ? 'got' : ''}">${b.got ? '★' : '☆'} <b>${b.name}</b> — ${b.how}</li>`).join('');
        document.querySelectorAll('.card[href]').forEach((card) => {
            const p = (store.pages || {})[card.getAttribute('href')];
            let tag = card.querySelector('.xp-card');
            if (!p || !Object.keys(p.done).length) { if (tag) tag.remove(); return; }
            if (!tag) { tag = document.createElement('span'); tag.className = 'xp-card'; card.querySelector('.open').before(tag); }
            tag.textContent = `★ ${Object.keys(p.done).length} of ${Object.keys(p.seen).length} done`;
        });
        if (last) {
            const news = s.badges.filter((b, i) => b.got && !last.badges[i].got).map((b) => `Badge: ${b.name}`);
            if (s.level > last.level) news.unshift(`Level ${s.level}!`);
            if (news.length) { toast.textContent = news.join(' · '); toast.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => toast.classList.remove('on'), 3500); }
        }
        last = s;
    }

    function sync(ticked) {
        const store = load();
        store.pages = store.pages || {};
        const all = boxes();
        if (all.length) {
            const list = all.map((el, i) => {
                const tag = el.closest('.ex') && el.closest('.ex').querySelector('.tag');
                return { id: el.dataset.id || el.id || 'n' + i, on: el.checked, pts: PTS[tag && tag.textContent.trim()] || 10 };
            });
            const sections = [...document.querySelectorAll('main section')].filter((sec) => {
                const own = sec.querySelectorAll('input[type=checkbox]');
                return own.length > 1 && [...own].every((b) => b.checked);
            }).length;
            store.pages[me] = merge(store.pages[me], list, sections);
        }
        if (ticked) store.days = [...new Set([...(store.days || []), today()])].slice(-60);
        save(store);
        paint(store);
    }

    const bar = document.querySelector('.md3-bar') || document.querySelector('.hero') || document.body;
    bar.append(hud);
    document.body.append(toast);
    sync(false);
    // After the page's own handlers have run (they may redraw the list).
    document.addEventListener('change', (e) => { if (e.target.type === 'checkbox') setTimeout(sync, 0, e.target.checked); });
    document.addEventListener('click', (e) => {
        if (!e.target.closest || !e.target.closest('button')) return;
        const reset = /^reset/i.test(e.target.closest('button').id);
        setTimeout(() => {
            // Reset leaves nothing ticked: forget the whole page, including items a filter is hiding.
            if (reset && boxes().length && !boxes().some((b) => b.checked)) { const s = load(); if (s.pages) delete s.pages[me]; save(s); }
            sync(false);
        }, 0);
    });
    root.addEventListener('pageshow', () => sync(false));    // back button: the index shows fresh numbers
})(this);
