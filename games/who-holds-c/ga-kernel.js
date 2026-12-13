// Game-Anything kernel: turns a pure rules definition into window.__GA__.
// The random generator lives inside the state, so reset/snapshot/restore are exact for free.
(function () {
  function makeKernel(def, makeReset) {
    let S = null;
    const listeners = [];
    let quiet = false;
    const clone = (x) => JSON.parse(JSON.stringify(x));

    function rand() {
      S._rng = (S._rng + 0x6d2b79f5) >>> 0;
      let t = S._rng;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    const tools = {
      rand,
      int: (lo, hi) => lo + Math.floor(rand() * (hi - lo + 1)),
      pick: (arr) => arr[Math.floor(rand() * arr.length)],
      chance: (p) => rand() < p,
      log: (text, kind) => { S.log.push({ t: S.turn, text, kind: kind || 'info' }); if (S.log.length > 60) S.log.shift(); },
    };
    const emit = (ev, a) => { if (!quiet) listeners.forEach((f) => f(ev, a)); };
    // A synchronous rules probe can suppress view notifications while it explores a snapshot.
    function withoutNotifications(run) {
      const previous = quiet;
      quiet = true;
      try { return run(); }
      finally { quiet = previous; }
    }

    function resetState(seed, setup, descriptor) {
      seed = (seed >>> 0) || 1;
      S = { _rng: Math.imul(seed, 2654435761) >>> 0, seed, turn: 0, log: [] };
      Object.assign(S, def.init(seed, tools));
      if (setup) setup(S);
      emit('reset', descriptor);
    }
    function status() { return def.status(S); }
    function legalActions() { return status() === 'playing' ? def.actions(S) : []; }
    function find(a) {
      const id = typeof a === 'string' ? a : a && a.id;
      return legalActions().find((x) => x.id === id);
    }
    function step(a) {
      const act = find(a);
      if (!act) return false;
      def.apply(S, act, tools);
      S.turn += 1;
      emit('step', act);
      return true;
    }
    return {
      def,
      on: (f) => listeners.push(f),
      get S() { return S; },
      api: {
        version: 1,
        withoutNotifications,
        reset: makeReset ? makeReset(resetState) : (seed) => resetState(seed),
        state: () => clone(S),
        status,
        legalActions: () => clone(legalActions()),
        step,
        progress: () => Math.max(0, Math.min(1, def.progress(S))),
        snapshot: () => clone(S),
        restore: (snap) => { S = clone(snap); emit('restore'); },
        actionTags: (a) => { const act = find(a); return act && def.tags ? def.tags(S, act) : []; },
        phase: () => (def.phase ? String(def.phase(S)) : 'all'),
      },
    };
  }

  const resultOutcomes = new Set(['won', 'lost', 'draw']);

  function runHistoryStore() {
    const limit = 5;
    const pathname = location.pathname;
    const directoryEntry = /\/(?:index\.html)?$/.test(pathname);
    const page = directoryEntry ? pathname.replace(/\/(?:index\.html)?$/, '') : pathname;
    const prefix = 'ga-history:' + encodeURIComponent(page) + ':';
    const session = Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');
    let sequence = 0;
    let unsaved = [];
    const valid = (entry) => resultOutcomes.has(entry?.outcome) && Number.isFinite(entry.at) && Math.abs(entry.at) <= 8.64e15;
    const rank = (entry) => Number.isSafeInteger(entry.rank) ? entry.rank : entry.at;
    const newest = (a, b) => rank(b) - rank(a) || b.order - a.order || b.key.localeCompare(a.key);

    function json(key) {
      try {
        return JSON.parse(localStorage.getItem(key) ?? 'null');
      } catch {
        return null;
      }
    }

    function read() {
      const saved = [];
      try {
        for (const key of Object.keys(localStorage)) {
          if (!key.startsWith(prefix)) continue;
          const entry = json(key);
          if (valid(entry)) saved.push({ ...entry, key });
        }
        saved.sort(newest);
        // A record is removable only when at least five newer saved records already exist.
        // Two tabs can prune the same older record without dropping either tab's new entry.
        for (const { key } of saved.splice(limit)) localStorage.removeItem(key);
      } catch { /* Browser storage can be unavailable. */ }
      return [...saved, ...unsaved].sort(newest).slice(0, limit);
    }

    return {
      read,
      matches: (key) => key === null || key.startsWith(prefix),
      append(outcome, { good, target }) {
        const key = prefix + session + '-' + String(++sequence).padStart(10, '0');
        const at = Date.now();
        const [latest] = read();
        // Use the wall clock for display and advance from the last saved position for ordering.
        const next = latest ? Math.max(at, Math.floor(rank(latest)) + 1) : at;
        const entry = { outcome, good, target, at, rank: next, order: performance.timeOrigin + performance.now() };
        // Each completion owns its key, so simultaneous tabs do not replace one another's results.
        try { localStorage.setItem(key, JSON.stringify(entry)); }
        catch { unsaved = [{ ...entry, key }, ...unsaved].slice(0, limit); }
      },
    };
  }

  function adoptStyle(css) {
    // A constructed sheet still applies where a host's content policy refuses inline <style>, as GameHub's does.
    const style = new CSSStyleSheet();
    style.replaceSync(css);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, style];
  }

  function createRunHistory() {
    const store = runHistoryStore();
    let list = document.querySelector('[data-ga-history]');
    let panel = list ? list.closest('[data-ga-history-container]') : document.querySelector('[data-ga-history-container]');
    const end = panel ?? document.querySelector('#end');
    if (!list) {
      list = document.createElement('ol');
      list.dataset.gaHistory = '';
      if (end) {
        const replay = end.querySelector('[data-ga-ui="restart"]');
        end.insertBefore(list, replay?.parentElement === end ? replay : null);
      } else {
        panel = document.createElement('aside');
        panel.dataset.gaRunHistory = '';
        panel.append(list);
        document.body.append(panel);
      }
    }
    let label = list.parentElement.querySelector('[data-ga-history-label]');
    if (!label) {
      label = document.createElement('p');
      label.dataset.gaHistoryLabel = '';
      list.before(label);
    }
    adoptStyle(`
      :is([data-ga-run-history], [data-ga-history-container]) {
        width: min(16rem, calc(100vw - 1.5rem)); box-sizing: border-box; padding: .5rem .75rem;
        max-height: 34dvh; overflow: auto; border: 1px solid; pointer-events: auto;
        color: var(--ga-ink, CanvasText); background: var(--ga-surface, Canvas);
      }
      [data-ga-run-history] {
        position: fixed; z-index: 2147483646; inset: 24dvh auto auto .75rem;
      }
      [data-ga-history-label] { margin: .25rem 0; font-weight: 600; }
      [data-ga-history] { margin: 0 0 .5rem; padding: 0; list-style: none; }
      [data-ga-history] li { display: flex; flex-wrap: wrap; gap: .25rem .5rem; align-items: baseline; }
      [data-ga-history] time { margin-inline-start: auto; }
      :is([data-ga-run-history], [data-ga-history-container], [data-ga-history-label], [data-ga-history])[hidden] { display: none !important; }
    `);

    let showing = false;
    let renderedLanguage;
    function visible(show) {
      list.hidden = label.hidden = !show;
      if (panel) panel.hidden = !show;
    }
    function render() {
      const entries = store.read();
      renderedLanguage = document.documentElement.lang;
      const lang = /^zh/i.test(renderedLanguage) ? 'zh-CN' : 'en';
      const [heading, won, lost, draw] = lang === 'zh-CN'
        ? ['最近五局', '胜利', '失败', '平局']
        : ['Last five games', 'Win', 'Loss', 'Draw'];
      const outcomes = { won, lost, draw };
      const date = new Intl.DateTimeFormat(lang, { dateStyle: 'short', timeStyle: 'short' });
      label.textContent = heading;
      list.replaceChildren(...entries.map(({ outcome, good, target, at }) => {
        const row = document.createElement('li');
        row.dataset.outcome = outcome;
        const result = document.createElement('span');
        result.className = 'rh-outcome';
        result.textContent = outcomes[outcome];
        row.append(result);
        if (Number.isFinite(good) && Number.isFinite(target)) {
          const score = document.createElement('span');
          score.className = 'rh-score';
          score.textContent = `${good} / ${target}`;
          row.append(score);
        }
        const time = document.createElement('time');
        time.className = 'rh-age';
        time.dateTime = new Date(at).toISOString();
        time.textContent = date.format(at);
        row.append(time);
        return row;
      }));
      visible(entries.length > 0);
    }
    window.addEventListener('storage', (event) => {
      if (showing && store.matches(event.key)) render();
    });
    new MutationObserver(() => {
      if (showing && document.documentElement.lang !== renderedLanguage) render();
    }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
    return {
      record: store.append,
      show() { showing = true; render(); },
      hide() { showing = false; visible(false); },
    };
  }

  window.GAKernel = makeKernel;
  if (typeof document !== 'undefined' && document.documentElement) watchForGame();

  function pauseFocus(menu, resume, fallback) {
    let previous;
    let open = false;
    const usable = (el) => el?.getClientRects().length && !el.closest('[inert]') && !el.matches(':disabled');
    const focus = (el) => el?.focus({ preventScroll: true });
    window.addEventListener('focusin', (event) => {
      if (open && !menu.contains(event.target)) focus(resume);
    }, true);
    window.addEventListener('keydown', (event) => {
      if (!open || event.key !== 'Tab') return;
      const items = [...menu.querySelectorAll('button, a[href], input, select, textarea, [tabindex]')]
        .filter((el) => el.tabIndex >= 0 && usable(el));
      const current = items.indexOf(document.activeElement);
      const next = current === -1 ? (event.shiftKey ? items.length - 1 : 0) :
        (current + (event.shiftKey ? -1 : 1) + items.length) % items.length;
      event.preventDefault();
      event.stopImmediatePropagation();
      focus(items[next] ?? resume);
    }, true);
    return {
      remember() { previous = document.activeElement; },
      show(next, restore) {
        if (open === next) return;
        open = next;
        if (open) focus(resume);
        else if (restore) focus(usable(previous) ? previous : fallback(previous));
      },
    };
  }

  function watchForGame() {
    const root = document.documentElement;
    const readyPanel = () => document.querySelector('[data-ga-run-ready]');
    const ownsFlow = () => root.dataset.gaFlow === 'off' ||
      [...document.querySelectorAll('[data-ga-ui="start"]')].some((start) => !readyPanel()?.contains(start));
    let api, controls;
    let state, history;
    let recorded = false;
    let lastFrame, frameTime, frozenAt;
    let frozenDuration = 0;
    let inFrame = false;
    // Convert input timestamps to the same time base as the wrapped animation frames.
    const playTime = (now = performance.now()) => Math.max(0, (frozenAt ?? now) - frozenDuration);
    const requestFrame = window.requestAnimationFrame;
    // One native request per callback preserves cancellation and ordering. All callbacks
    // in a frame see the same timestamp, even if one of them pauses or resumes the game.
    const runFrame = (callback) => requestFrame.call(window, (now) => {
      if (now !== lastFrame) {
        frameTime = playTime(now);
        lastFrame = now;
      }
      inFrame = true;
      try { callback(frameTime); }
      finally { inFrame = false; }
      if (state === 'playing' && api) {
        const outcome = api.status();
        if (outcome !== 'playing') finish(outcome, true);
      }
    });
    if (!ownsFlow()) {
      window.GAPlayTime = playTime;
      if (requestFrame) window.requestAnimationFrame = runFrame;
    }

    function setState(next) {
      if (state === next) return;
      const now = performance.now();
      // Let result-screen animations finish. Count frozen time even if no animation frame ran.
      if (next === 'ready' || next === 'paused') frozenAt ??= now;
      else if (frozenAt !== undefined) {
        frozenDuration += now - frozenAt;
        frozenAt = undefined;
      }
      state = next;
      root.dataset.gaState = next;
      controls.show(next);
      window.dispatchEvent(new Event('ga:run-state'));
    }

    const wrapped = new WeakSet();
    let resetArgs;
    let flowReset = false;
    // The flow's own Reset returns to Ready. A reset from the game or an agent starts a fresh round
    // in place, so a game's own Play or Retry control keeps working during and after a run.
    function restart() {
      flowReset = true;
      try { api.reset(...(resetArgs ?? [api.state().seed])); }
      finally { flowReset = false; }
    }
    function finish(outcome, complete) {
      if (resultOutcomes.has(outcome)) {
        history ??= createRunHistory();
        if (complete && !recorded) {
          history.record(outcome, api.state());
          recorded = true;
        }
        history.show();
      }
      if (controls) setState('ended');
    }
    function bind(game, managed) {
      if (wrapped.has(game)) return;
      wrapped.add(game);
      const { step, reset, restore, withoutNotifications } = game;
      let probing = false;
      if (withoutNotifications) game.withoutNotifications = function (run) {
        const previous = probing;
        probing = true;
        try { return withoutNotifications.call(this, run); }
        finally { probing = previous; }
      };
      game.step = function (...args) {
        if (game !== api || probing) return step.apply(this, args);
        if (managed && (state === 'paused' || (state === 'ready' && inFrame))) return false;
        const result = step.apply(this, args);
        if (result) {
          if (managed && state === 'ready') setState('playing');
          const outcome = game.status();
          if (outcome !== 'playing') finish(outcome, true);
        }
        return result;
      };
      game.reset = function (...args) {
        const result = reset.apply(this, args);
        if (game === api && !probing) {
          resetArgs = args;
          recorded = false;
          history?.hide();
          if (managed) setState(flowReset || state === 'ready' || state === 'paused' ? 'ready' : 'playing');
        }
        return result;
      };
      if (restore) game.restore = function (...args) {
        const result = restore.apply(this, args);
        if (game === api && !probing) {
          const outcome = game.status();
          if (outcome !== 'playing') finish(outcome, false);
          else {
            history?.hide();
            if (managed && state === 'ended') setState('playing');
          }
        }
        return result;
      };
    }

    Object.defineProperty(window, '__GA__', {
      configurable: true, enumerable: true,
      get: () => api,
      set(game) {
        if (api === game) return;
        api = game;
        if (!game || typeof game.step !== 'function' || typeof game.reset !== 'function') return;
        if (!controls) {
          // Markup may have been parsed after the kernel script, before publication.
          if (ownsFlow()) {
            if (window.requestAnimationFrame === runFrame) window.requestAnimationFrame = requestFrame;
            if (window.GAPlayTime === playTime) delete window.GAPlayTime;
            bind(game, false);
            Object.defineProperty(window, '__GA__', { value: game, writable: true, configurable: true, enumerable: true });
            return;
          }
          controls = flowControls(setState, restart, readyPanel());
          if (!document.querySelector('[data-ga-turn]')) root.dataset.gaTurn = 'turn';
        }
        resetArgs = undefined;
        recorded = false;
        history?.hide();
        bind(game, true);
        setState('ready');
      },
    });
  }

  function flowControls(setState, restart, authoredReady) {
    const root = document.documentElement;
    const host = document.createElement('div');
    host.dataset.gaFlowControls = '';
    adoptStyle(`
      [data-ga-flow-controls] { display: contents; }
      /* An open run panel is modal: a near-clear backdrop marks the scene behind it as inert. In play the host has no box. */
      [data-ga-flow-controls]:has(> .ga-panel:not([hidden])) { display: block; position: fixed; inset: 0; z-index: 2147483647; pointer-events: none; background: rgba(0,0,0,0.01); }
      [data-ga-flow-controls] > :is(.ga-panel, button) { z-index: 2147483647; }
      [data-ga-flow-controls] [hidden] { display: none !important; }
      [data-ga-flow-controls] .ga-panel {
        position: fixed; inset: 50% auto auto 50%; transform: translate(-50%, -50%);
        box-sizing: border-box; margin: 0; width: min(24rem, 92vw); max-height: 86dvh; overflow: auto;
        padding: var(--ga-space-lg, 1rem); background: var(--ga-surface, revert); color: var(--ga-ink, revert);
        pointer-events: auto; overflow-wrap: anywhere;
      }
      [data-ga-flow-controls] :is(h2, p) { margin: 0 0 var(--ga-space-md, .75rem); }
      [data-ga-run-ready][hidden], #pause[hidden], #end-reset[hidden] { display: none !important; }
      [data-ga-flow-controls] button { min-height: 44px; min-width: 44px; pointer-events: auto; }
      [data-ga-flow-controls] button + button { margin-inline-start: var(--ga-space-sm, .5rem); }
      [data-ga-flow-controls] > button { position: fixed; inset-inline-end: var(--ga-space-sm, .5rem); top: 25%; }
    `);

    function element(tag, parent) {
      const el = document.createElement(tag);
      parent.append(el);
      return el;
    }
    function panel() {
      const el = element('dialog', host);
      el.className = 'ga-panel';
      el.setAttribute('aria-modal', 'true');
      el.open = true;
      return el;
    }
    function button(parent, name, action, existing) {
      const el = existing ?? element('button', parent);
      el.type = 'button';
      el.classList.add('ga-button');
      el.dataset.gaUi = name;
      el.addEventListener('click', (event) => {
        if (name === 'pause' && existing) event.stopImmediatePropagation();
        else event.stopPropagation();
        action();
      }, { capture: name === 'pause' && Boolean(existing) });
      return el;
    }
    const play = () => setState('playing');
    const pause = button(host, 'pause', () => setState('paused'), document.querySelector('button#pause'));
    const ready = authoredReady ?? panel();
    const title = ready.querySelector('h2') ?? element('h2', ready);
    const goal = ready.querySelector('[data-ga-goal]') ?? element('p', ready);
    const rules = ready.querySelector('#rules') ?? element('p', ready);
    const start = button(ready, 'start', play, ready.querySelector('[data-ga-ui="start"]'));
    const menu = authoredReady ? document.querySelector('#menu') : panel();
    const heading = menu.querySelector('h2') ?? element('h2', menu);
    const resume = button(menu, 'resume', play, menu.querySelector('[data-ga-ui="resume"]'));
    const reset = button(menu, 'reset', restart, menu.querySelector('[data-ga-ui="reset"]'));
    const endReset = button(host, 'reset', restart, authoredReady && document.querySelector('#end-reset'));
    const focus = pauseFocus(menu, resume, () => pause);
    for (const dialog of [ready, menu]) {
      dialog.setAttribute('role', 'dialog');
      dialog.setAttribute('aria-modal', 'true');
    }
    (document.body || root).append(host);

    const strings = {
      en: { title: 'Ready to play', goal: 'Follow the prompts in the game.',
        first: 'Choose Start to begin.',
        start: 'Start', pause: 'Pause', heading: 'Paused', resume: 'Resume', reset: 'Restart', endReset: 'Back to start' },
      zh: { title: '准备开始', goal: '跟随游戏提示完成目标。',
        first: '选择「开始」进入游戏。',
        start: '开始', pause: '暂停', heading: '已暂停', resume: '继续', reset: '重来', endReset: '返回开始' },
    };
    const sourceTitle = [...document.querySelectorAll('[data-ga-copy="title"]')].find((el) => !ready.contains(el));
    const sourceGoal = [...document.querySelectorAll('[data-ga-goal], #goal, #brief')].find((el) => !ready.contains(el));
    function translate() {
      const copy = /^zh/i.test(root.lang) ? strings.zh : strings.en;
      title.textContent = sourceTitle?.textContent.trim() || document.title || copy.title;
      goal.textContent = sourceGoal?.textContent.trim() || copy.goal;
      rules.textContent = copy.first;
      for (const [key, el] of Object.entries({ start, pause, heading, resume, reset })) {
        if (el.textContent !== copy[key]) el.textContent = copy[key];
      }
      endReset.textContent = copy.endReset;
      ready.setAttribute('aria-label', title.textContent);
      menu.setAttribute('aria-label', heading.textContent);
    }
    const observer = new MutationObserver(translate);
    observer.observe(root, { attributes: true, attributeFilter: ['lang'] });
    for (const source of [sourceTitle, sourceGoal, document.querySelector('title')]) {
      if (source) observer.observe(source, { childList: true, subtree: true, characterData: true });
    }
    translate();

    const allowed = '[data-ga-ui="start"], [data-ga-ui="pause"], [data-ga-ui="resume"], [data-ga-ui="reset"], [data-ga-locale-switch], #mute, #sound, .toggles';
    function gate(event) {
      const state = root.dataset.gaState;
      const control = event.target.closest?.(allowed);
      let action;
      if (event.type === 'keydown' && !event.ctrlKey && !event.metaKey && !event.altKey) {
        if (event.key === 'Escape' && state === 'playing') action = () => setState('paused');
        if (event.key === 'Escape' && state === 'paused') action = play;
        if (event.key.toLowerCase() === 'r' && state === 'paused') action = () => reset.click();
        if (event.key.toLowerCase() === 'r' && state === 'ended') action = restart;
        if ((event.key === 'Enter' || event.key === ' ') && state === 'ready' && (!control || control === start)) action = play;
      }
      if (action) {
        event.preventDefault();
        event.stopImmediatePropagation();
        if (!event.repeat) action();
      } else if (state === 'ready' || state === 'paused') {
        // Keep native menu navigation available while blocking gameplay listeners.
        const menuField = state === 'paused' && event.target.closest?.('input, select, label') && menu.contains(event.target);
        if (menuField) return;
        if (event.type === 'keydown' || !control) {
          if (!control && event.key !== 'Tab') event.preventDefault();
          event.stopImmediatePropagation();
        }
      }
    }
    for (const type of ['keydown', 'pointerdown', 'click']) window.addEventListener(type, gate, true);

    return {
      show(state) {
        if (state === 'paused') focus.remember();
        if (state === 'playing' && (ready.contains(document.activeElement) || menu.contains(document.activeElement))) {
          document.activeElement.blur();
        }
        ready.hidden = state !== 'ready';
        menu.hidden = state !== 'paused';
        pause.hidden = state !== 'playing';
        endReset.hidden = state !== 'ended';
        focus.show(state === 'paused', state === 'playing');
        if (state === 'ready') start.focus({ preventScroll: true });
      },
    };
  }
})();
