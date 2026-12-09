(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var root = document.documentElement;
  var SVG_NS = 'http://www.w3.org/2000/svg';

  // ---- Theme (Broadcast Dark default, toggleable to Light) ----
  var saved = null;
  try { saved = localStorage.getItem('theme'); } catch (e) {}
  root.setAttribute('data-theme', saved || 'dark');
  $('theme-toggle').addEventListener('click', function () {
    var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('theme', next); } catch (e) {}
  });

  // ---- KST helpers ----
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function kst(iso) {
    if (!iso) return null;
    var d = new Date(iso);
    if (isNaN(d.getTime())) return null;
    try {
      var formatter = new Intl.DateTimeFormat('ko-KR', {
        timeZone: 'Asia/Seoul',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      });
      var parts = {};
      formatter.formatToParts(d).forEach(function (p) { parts[p.type] = p.value; });
      return parts.year + '-' + parts.month + '-' + parts.day + ' ' + parts.hour + ':' + parts.minute + ' KST';
    } catch (e) {
      var k = new Date(d.getTime() + 9 * 3600 * 1000);
      return k.getUTCFullYear() + '-' + pad(k.getUTCMonth() + 1) + '-' + pad(k.getUTCDate()) +
        ' ' + pad(k.getUTCHours()) + ':' + pad(k.getUTCMinutes()) + ' KST';
    }
  }

  // ---- Competition badge SVG helpers ----
  function svgEl(tag, attrs) {
    var node = document.createElementNS(SVG_NS, tag);
    Object.keys(attrs).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    return node;
  }
  function compBadge(name) {
    var raw = String(name || '').trim();
    var upper = raw.toUpperCase();
    var isLaliga = upper.indexOf('LALIGA') !== -1 || upper.indexOf('LA LIGA') !== -1;
    var isUcl = upper === 'UCL' || upper.indexOf('CHAMPIONS') !== -1;

    var span = el('span', 'badge-comp ' + (isLaliga ? 'badge-comp--laliga' : isUcl ? 'badge-comp--ucl' : 'badge-comp--default'));
    if (isLaliga) {
      var s1 = svgEl('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
      s1.appendChild(svgEl('path', { d: 'M11 2L3 14h5.5l-2 4L14 11H8.5L13 2z', fill: '#FFFFFF' }));
      s1.appendChild(svgEl('path', { d: 'M18 2l-9 15h6.5l-2 5L22 14h-6L21 2z', fill: '#FFFFFF' }));
      span.appendChild(s1);
      span.appendChild(document.createTextNode('LALIGA'));
    } else if (isUcl) {
      var s2 = svgEl('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
      s2.appendChild(svgEl('circle', { cx: '12', cy: '12', r: '10', fill: 'none', stroke: '#FFFFFF', 'stroke-width': '1.6' }));
      s2.appendChild(svgEl('polygon', { points: '12,6.5 13.6,10.2 17.5,10.5 14.5,13 15.4,16.8 12,14.8 8.6,16.8 9.5,13 6.5,10.5 10.4,10.2', fill: '#FFFFFF' }));
      span.appendChild(s2);
      span.appendChild(document.createTextNode('UCL'));
    } else if (upper.indexOf('COPA') !== -1) {
      span.className = 'badge-comp badge-comp--copa';
      span.appendChild(document.createTextNode('COPA'));
    } else if (upper.indexOf('EUROPA') !== -1 || upper === 'UEL') {
      span.className = 'badge-comp badge-comp--uel';
      span.appendChild(document.createTextNode('UEL'));
    } else {
      span.appendChild(document.createTextNode(raw));
    }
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
        '공식 채널(@atleticodemadrid)에 업로드되는 경기 하이라이트만 자동으로 수집되어 이곳에 표시됩니다.';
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
