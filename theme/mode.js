// Dark is the default; the switch in the top bar makes it light. The choice is kept in localStorage 'theme'.
// build.js puts this in <head>, so the mode is set before anything is drawn.
(() => {
    const root = document.documentElement;
    const saved = () => { try { return localStorage.getItem('theme') === 'light' ? 'light' : 'dark'; } catch (e) { return 'dark'; } };
    const show = (mode) => {
        root.dataset.theme = mode;
        const button = document.querySelector('.md3-mode');
        if (button) button.ariaLabel = button.title = `Switch to ${mode === 'dark' ? 'light' : 'dark'} mode`;
    };
    const restore = () => show(saved());
    restore();
    addEventListener('DOMContentLoaded', restore);     // the button exists now: give it the right label
    addEventListener('pageshow', restore);             // back button: the choice may have changed on another page
    addEventListener('storage', restore);              // changed in another tab
    addEventListener('beforeprint', () => show('light'));
    addEventListener('afterprint', restore);
    addEventListener('click', (e) => {
        if (!e.target.closest('.md3-mode')) return;
        const mode = root.dataset.theme === 'dark' ? 'light' : 'dark';
        try { localStorage.setItem('theme', mode); } catch (err) { /* private mode: lasts until reload */ }
        show(mode);
    });
})();
