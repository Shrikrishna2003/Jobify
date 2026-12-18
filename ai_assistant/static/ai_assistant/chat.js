/* Jobify assistant widget. Builds its own DOM and talks to /ai/*.
   All text is inserted with textContent, never innerHTML. */
(function () {
  'use strict';
  var root = document.getElementById('jobify-ai');
  if (!root) return;

  var urls = { history: root.dataset.historyUrl, chat: root.dataset.chatUrl, reset: root.dataset.resetUrl };
  var csrf = root.dataset.csrf;
  var state = { open: false, busy: false, loaded: false, suggestions: [], greeting: '' };
  var els = {};

  function h(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text != null) el.textContent = text;
    return el;
  }

  function safeUrl(url) {
    return typeof url === 'string' && (url.charAt(0) === '/' && url.charAt(1) !== '/' || /^https:\/\//i.test(url));
  }

  /* ---- tiny markdown: paragraphs, "- " / "1. " lists, **bold**, `code` ---- */
  function inline(parent, text) {
    text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach(function (part) {
      if (!part) return;
      if (part.slice(0, 2) === '**' && part.slice(-2) === '**' && part.length > 4) {
        parent.appendChild(h('strong', null, part.slice(2, -2)));
      } else if (part.charAt(0) === '`' && part.slice(-1) === '`' && part.length > 2) {
        parent.appendChild(h('code', null, part.slice(1, -1)));
      } else {
        parent.appendChild(document.createTextNode(part));
      }
    });
  }

  function renderText(container, text) {
    var list = null, para = [];
    function flushPara() {
      if (!para.length) return;
      var p = h('p');
      para.forEach(function (line, i) { if (i) p.appendChild(document.createElement('br')); inline(p, line); });
      container.appendChild(p);
      para = [];
    }
    String(text).split('\n').forEach(function (raw) {
      var line = raw.trim(), m;
      if ((m = /^[-*]\s+(.*)$/.exec(line))) {
        flushPara();
        if (!list || list.tagName !== 'UL') { list = h('ul'); container.appendChild(list); }
        inline(list.appendChild(h('li')), m[1]);
      } else if ((m = /^\d+[.)]\s+(.*)$/.exec(line))) {
        flushPara();
        if (!list || list.tagName !== 'OL') { list = h('ol'); container.appendChild(list); }
        inline(list.appendChild(h('li')), m[1]);
      } else if (!line) {
        flushPara(); list = null;
      } else {
        list = null; para.push(line);
      }
    });
    flushPara();
  }

  /* ---- cards ---- */
  function renderCard(card) {
    var el = h('article', 'ai-card');
    var top = h('div', 'ai-card-top');
    var titles = h('div');
    titles.appendChild(h('h3', null, card.title || ''));
    if (card.subtitle) titles.appendChild(h('p', 'ai-sub', card.subtitle));
    top.appendChild(titles);
    if (card.badge) top.appendChild(h('span', 'ai-badge', card.badge));
    el.appendChild(top);

    if (card.meta && card.meta.length) {
      var meta = h('ul', 'ai-meta');
      card.meta.forEach(function (item) { meta.appendChild(h('li', null, item)); });
      el.appendChild(meta);
    }
    if (typeof card.score === 'number') {
      var score = h('div', 'ai-score');
      score.appendChild(h('span', null, (card.score_label || 'Match') + ' ' + card.score + '%'));
      var bar = h('div', 'ai-score-bar');
      bar.setAttribute('role', 'img');
      bar.setAttribute('aria-label', (card.score_label || 'Match') + ' ' + card.score + ' percent');
      var fill = h('div', 'ai-score-fill');
      fill.style.width = Math.max(0, Math.min(100, card.score)) + '%';
      bar.appendChild(fill);
      score.appendChild(bar);
      el.appendChild(score);
    }
    if (card.chips && card.chips.length) {
      var chips = h('div', 'ai-chips');
      card.chips.forEach(function (chip) {
        var kind = ['match', 'gap', 'skill'].indexOf(chip.kind) >= 0 ? chip.kind : 'skill';
        var c = h('span', 'ai-chip ' + kind);
        if (kind === 'match') c.appendChild(h('span', 'ai-sr', 'Matched: '));
        if (kind === 'gap') c.appendChild(h('span', 'ai-sr', 'Missing: '));
        c.appendChild(document.createTextNode(chip.text));
        chips.appendChild(c);
      });
      el.appendChild(chips);
    }
    if (card.body) el.appendChild(h('p', 'ai-body', card.body));
    var links = (card.links || []).filter(function (l) { return safeUrl(l.url); });
    if (links.length) {
      var row = h('div', 'ai-links');
      links.forEach(function (l) {
        var a = h('a', null, l.label);
        a.href = l.url;
        if (/^https:/i.test(l.url)) { a.target = '_blank'; a.rel = 'noopener noreferrer'; }
        row.appendChild(a);
      });
      el.appendChild(row);
    }
    return el;
  }

  /* ---- log ---- */
  function scrollDown() { els.log.scrollTop = els.log.scrollHeight; }

  function addMessage(sender, text, cards) {
    var bubble = h('div', 'ai-msg ' + (sender === 'user' ? 'ai-user' : 'ai-bot'));
    if (sender === 'user') bubble.textContent = text; else renderText(bubble, text);
    els.log.appendChild(bubble);
    if (cards && cards.length) {
      var wrap = h('div', 'ai-cards');
      cards.forEach(function (card) { wrap.appendChild(renderCard(card)); });
      els.log.appendChild(wrap);
    }
    scrollDown();
  }

  function addError(text) {
    els.log.appendChild(h('div', 'ai-msg ai-err', text));
    scrollDown();
  }

  function showIntro() {
    els.intro = h('div', 'ai-intro');
    els.intro.appendChild(h('p', null, state.greeting));
    var list = h('div', 'ai-suggest');
    state.suggestions.forEach(function (text) {
      var b = h('button', null, text);
      b.type = 'button';
      b.addEventListener('click', function () { send(text); });
      list.appendChild(b);
    });
    els.intro.appendChild(list);
    els.log.appendChild(els.intro);
  }

  function clearIntro() { if (els.intro) { els.intro.remove(); els.intro = null; } }

  /* ---- network ---- */
  function request(url, options) {
    options = options || {};
    options.credentials = 'same-origin';
    options.headers = Object.assign({ 'X-CSRFToken': csrf }, options.headers || {});
    return fetch(url, options).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) { var e = new Error(data.error || 'Something went wrong. Please try again.'); e.status = res.status; throw e; }
        return data;
      });
    });
  }

  function setBusy(busy) {
    state.busy = busy;
    els.send.disabled = busy;
    els.input.disabled = busy;
  }

  function send(text) {
    text = (text || '').trim();
    if (!text || state.busy) return;
    clearIntro();
    addMessage('user', text);
    els.input.value = '';
    setBusy(true);
    var wait = h('div', 'ai-msg ai-bot ai-wait');
    wait.setAttribute('aria-label', 'Assistant is working');
    wait.appendChild(document.createTextNode('Working on it'));
    ['.', '.', '.'].forEach(function (d) { wait.appendChild(h('span', null, d)); });
    els.log.appendChild(wait);
    scrollDown();

    request(urls.chat, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text })
    }).then(function (data) {
      wait.remove();
      addMessage('assistant', data.reply, data.cards);
    }).catch(function (err) {
      wait.remove();
      addError(err.message);
    }).then(function () {
      setBusy(false);
      els.input.focus();
    });
  }

  /* ---- build UI ---- */
  function build() {
    els.launcher = h('button', 'ai-launcher', 'Ask Jobify');
    els.launcher.type = 'button';
    els.launcher.setAttribute('aria-expanded', 'false');
    els.launcher.setAttribute('aria-controls', 'jobify-ai-panel');

    els.panel = h('section', 'ai-panel');
    els.panel.id = 'jobify-ai-panel';
    els.panel.setAttribute('aria-label', 'Jobify assistant');
    els.panel.hidden = true;

    var head = h('header', 'ai-head');
    head.appendChild(h('h2', null, 'Jobify assistant'));
    var fresh = h('button', null, 'New chat'); fresh.type = 'button';
    var close = h('button', null, 'Close'); close.type = 'button';
    head.appendChild(fresh); head.appendChild(close);

    els.log = h('div', 'ai-log');
    els.log.setAttribute('role', 'log');
    els.log.setAttribute('aria-live', 'polite');

    var form = h('form', 'ai-form');
    els.input = h('textarea');
    els.input.rows = 1;
    els.input.maxLength = 1500;
    els.input.placeholder = 'Type your question';
    els.input.setAttribute('aria-label', 'Message to the Jobify assistant');
    els.send = h('button', null, 'Send');
    els.send.type = 'submit';
    form.appendChild(els.input); form.appendChild(els.send);

    els.panel.appendChild(head); els.panel.appendChild(els.log); els.panel.appendChild(form);
    root.appendChild(els.panel); root.appendChild(els.launcher);

    els.launcher.addEventListener('click', function () { toggle(true); });
    close.addEventListener('click', function () { toggle(false); els.launcher.focus(); });
    fresh.addEventListener('click', newChat);
    form.addEventListener('submit', function (e) { e.preventDefault(); send(els.input.value); });
    els.input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(els.input.value); }
    });
    els.panel.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { toggle(false); els.launcher.focus(); }
    });
  }

  function toggle(open) {
    state.open = open;
    els.panel.hidden = !open;
    els.launcher.hidden = open;
    els.launcher.setAttribute('aria-expanded', String(open));
    if (open) { els.input.focus(); scrollDown(); }
  }

  function newChat() {
    if (state.busy) return;
    request(urls.reset, { method: 'POST' }).then(function () {
      els.log.textContent = '';
      showIntro();
    }).catch(function (err) { addError(err.message); });
  }

  /* ---- start: only show for accounts the server says may use it ---- */
  request(urls.history).then(function (data) {
    state.suggestions = data.suggestions || [];
    state.greeting = data.greeting || '';
    build();
    root.hidden = false;
    if (data.messages && data.messages.length) {
      data.messages.forEach(function (m) { addMessage(m.sender, m.content, m.cards); });
    } else {
      showIntro();
    }
    if (!data.configured) addError('The assistant is not configured yet. Ask the site admin to set GEMINI_API_KEY.');
  }).catch(function () { root.remove(); });
})();
