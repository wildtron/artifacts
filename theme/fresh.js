// Keeps an open page up to date: it asks the site for versions.json when you come back to the tab, and once a
// minute while you look at it. If this page has a newer version, it reloads and puts you back where you were.
// build.js writes versions.json, and this page's own version into data-version. Check: theme/fresh.test.mjs
(function () {
    const me = document.getElementById('md3-fresh').dataset, KEY = 'fresh:' + me.page;
    const box = { get: () => { try { return JSON.parse(sessionStorage.getItem(KEY)); } catch (e) { return null; } },
        set: (v) => { try { sessionStorage.setItem(KEY, JSON.stringify(v)); return true; } catch (e) { return false; } } };

    // Names that survive a change elsewhere on the page: the text, and which one it is among equals.
    const named = (selector, text) => {
        const count = {};
        return [...document.querySelectorAll(selector)].map((el) => {
            const part = el.parentElement.closest('[id]'), name = (part ? part.id : '') + '/' + text(el);
            count[name] = (count[name] || 0) + 1;
            return [name + '/' + count[name], el];
        });
    };
    const sections = () => named('main details', (el) => (el.querySelector('summary') || el).textContent.trim());
    const headings = () => named('main h1, main h2, main h3, main h4, main summary', (el) => el.textContent.trim())
        .filter(([, el]) => el.getClientRects().length);

    function place() {
        const near = headings().map(([name, el]) => [name, el.getBoundingClientRect().top])
            .sort((a, b) => Math.abs(a[1]) - Math.abs(b[1]))[0];
        return { open: sections().map(([name, el]) => [name, el.open]), near, y: scrollY };
    }
    function restore(was) {
        const open = new Map(was.open);
        for (const [name, el] of sections()) if (open.has(name)) el.open = open.get(name);
        const same = was.near && headings().find(([name]) => name === was.near[0]);
        scrollTo({ top: same ? scrollY + same[1].getBoundingClientRect().top - was.near[1] : was.y, behavior: 'instant' });
    }

    const was = box.get();
    if (was && was.place) {
        restore(was.place);
        // Until the page has loaded, the browser would still scroll to the old spot if we let it.
        addEventListener('load', () => setTimeout(() => { restore(was.place); history.scrollRestoration = 'auto'; }));
        box.set({ tried: was.tried });
    }

    const busy = () => !getSelection().isCollapsed || (document.activeElement.matches('input:not([type=checkbox]), textarea') && document.activeElement.value);
    async function look() {
        if (document.hidden || busy()) return;
        try {
            const newest = (await (await fetch('versions.json', { cache: 'no-store' })).json())[me.page];
            const last = box.get();
            if (!newest || newest === me.version || (last && last.tried === newest) || busy()) return;
            if (!box.set({ tried: newest, place: place() })) return;   // can't remember it tried: could reload forever
            history.scrollRestoration = 'manual';
            location.reload();
        } catch (e) { /* offline or logged out: try again later */ }
    }
    if (!location.protocol.startsWith('http')) return;   // opened as a file
    document.addEventListener('visibilitychange', look);
    addEventListener('focus', look);
    addEventListener('pageshow', look);
    setInterval(look, 60000);
})();
