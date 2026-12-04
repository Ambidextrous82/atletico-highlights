(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var root = document.documentElement;

  // ---- Theme ----
  var saved = null;
  try { saved = localStorage.getItem('theme'); } catch (e) {}
  if (saved) root.setAttribute('data-theme', saved);
  $('theme-toggle').addEventListener('click', function () {
    var cur = root.getAttribute('data-theme') ||
      (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    var next = cur === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('theme', next); } catch (e) {}
  });

  // ---- KST helpers ----
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function kst(iso) {
    if (!iso) return null;
    var d = new Date(iso);
    if (isNaN(d)) return null;
    var k = new Date(d.getTime() + 9 * 3600 * 1000);
    return k.getUTCFullYear() + '-' + pad(k.getUTCMonth() + 1) + '-' + pad(k.getUTCDate()) +
      ' ' + pad(k.getUTCHours()) + ':' + pad(k.getUTCMinutes()) + ' KST';
  }

  // ---- Official competition SVG emblems ----
  var COMP_META = {
    'LaLiga': {
      cls: 'badge-comp--laliga',
      label: 'LALIGA',
      svg: '<svg class="badge-comp__svg" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 5v14h6.5v-3.2H8.4V5H5zm8.2 0v14H20v-3.2h-3.4V5h-3.4z" fill="currentColor"/></svg>'
    },
    'UCL': {
      cls: 'badge-comp--ucl',
      label: 'UCL',
      svg: '<svg class="badge-comp__svg" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="9.5" stroke="currentColor" stroke-width="1.5"/><path d="M12 4.5l1.6 3.8 4.1.3-3.1 2.7 1 4-3.6-2.2-3.6 2.2 1-4-3.1-2.7 4.1-.3L12 4.5z" fill="currentColor"/></svg>'
    },
    'Copa del Rey': {
      cls: 'badge-comp--copa',
      label: 'COPA',
      svg: '<svg class="badge-comp__svg" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M7 4h10v4a5 5 0 0 1-10 0V4zm-3 1h3v3H5.5A1.5 1.5 0 0 1 4 6.5V5zm13 0h3v1.5A1.5 1.5 0 0 1 18.5 8H17V5zm-6 8h2v4h3v2H8v-2h3v-4z" fill="currentColor"/></svg>'
    },
    'Europa League': {
      cls: 'badge-comp--uel',
      label: 'UEL',
      svg: '<svg class="badge-comp__svg" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="2"/><path d="M8 9h8v2.2h-5v1.6h4.2V15H11v1.8h5V19H8V9z" fill="currentColor"/></svg>'
    }
  };

  function compBadge(comp) {
    var m = COMP_META[comp] || {
      cls: '',
      label: comp,
      svg: '<svg class="badge-comp__svg" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="8.5" stroke="currentColor" stroke-width="1.8"/><circle cx="12" cy="12" r="2.5" fill="currentColor"/></svg>'
    };
    var span = el('span', 'badge-comp' + (m.cls ? ' ' + m.cls : ''));
    span.innerHTML = m.svg;
    span.appendChild(document.createTextNode(m.label));
    return span;
  }

  // ---- Rendering ----
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function card(h) {
    var id = encodeURIComponent(h.video_id);
    var a = el('a', 'card');
    a.href = 'https://www.youtube.com/watch?v=' + id;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.setAttribute('aria-label', (h.title || '하이라이트') + ' - YouTube에서 보기');

    var thumb = el('div', 'card__thumb');
    var img = document.createElement('img');
    img.src = h.thumbnail_url || ('https://i.ytimg.com/vi/' + id + '/hqdefault.jpg');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    thumb.appendChild(img);
    if (h.competition) thumb.appendChild(compBadge(h.competition));
    thumb.appendChild(el('span', 'ext-icon', '↗'));
    if (h.duration) thumb.appendChild(el('span', 'badge-duration', h.duration));
    a.appendChild(thumb);

    var body = el('div', 'card__body');
    if (h.score_badge) {
      var row = el('div', 'card__meta-row');
      row.appendChild(el('span', 'badge-score', String(h.score_badge).replace(/\s*-\s*/, ' - ')));
      body.appendChild(row);
    }
    body.appendChild(el('h3', 'card__title', h.title || ''));
    body.appendChild(el('div', 'card__date', kst(h.published_at) || ''));
    a.appendChild(body);
    return a;
  }

  function render(data) {
    var meta = data.meta || {};
    var list = (data.highlights || []).slice().sort(function (a, b) {
      return new Date(b.published_at) - new Date(a.published_at);
    });
    $('last-checked').textContent = kst(meta.last_checked_at) || '대기 중';

    var grid = $('grid');
    grid.textContent = '';
    if (!list.length) {
      grid.hidden = true;
      $('empty').hidden = false;
      var since = kst(meta.initialized_at);
      $('empty-desc').textContent = (since ? '기준 시각(' + since + ') 이후 ' : '') +
        '공식 채널에 업로드되는 경기 하이라이트만 자동으로 수집되어 이곳에 표시됩니다.';
      return;
    }
    $('empty').hidden = true;
    grid.hidden = false;
    list.forEach(function (h) { grid.appendChild(card(h)); });
  }

  function load() {
    return fetch('./data/highlights.json', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { $('error').hidden = true; render(d); })
      .catch(function () {
        $('grid').hidden = true; $('empty').hidden = true; $('error').hidden = false;
        $('last-checked').textContent = '확인 불가';
      });
  }
  load();
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });

  // ---- Install banner (hidden when standalone) ----
  var standalone = window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
  var dismissed = false;
  try { dismissed = localStorage.getItem('install-dismissed') === '1'; } catch (e) {}
  if (!standalone && !dismissed && /Android|iPhone|iPad|iPod/i.test(navigator.userAgent)) {
    var ios = /iPhone|iPad|iPod/i.test(navigator.userAgent);
    $('install-text').textContent = ios
      ? '공유 버튼 ⎙ → "홈 화면에 추가"로 앱처럼 사용하세요.'
      : '브라우저 메뉴 ⋮ → "홈 화면에 추가"로 앱처럼 사용하세요.';
    $('install-banner').hidden = false;
  }
  $('install-close').addEventListener('click', function () {
    $('install-banner').hidden = true;
    try { localStorage.setItem('install-dismissed', '1'); } catch (e) {}
  });

  // ---- Service worker ----
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('./sw.js').catch(function () {});
    });
  }
})();
