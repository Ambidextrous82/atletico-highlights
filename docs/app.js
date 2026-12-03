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
  function nextEightKst() {
    var now = new Date();
    var k = new Date(now.getTime() + 9 * 3600 * 1000);
    var t = Date.UTC(k.getUTCFullYear(), k.getUTCMonth(), k.getUTCDate(), 8, 0) - 9 * 3600 * 1000;
    if (t <= now.getTime()) t += 24 * 3600 * 1000;
    return new Date(t).toISOString();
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

    var thumb = el('div', 'card__thumb');
    var img = document.createElement('img');
    img.src = h.thumbnail_url || ('https://i.ytimg.com/vi/' + id + '/hqdefault.jpg');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    thumb.appendChild(img);
    if (h.competition) thumb.appendChild(el('span', 'badge-comp', h.competition));
    thumb.appendChild(el('span', 'ext-icon', '↗'));
    a.appendChild(thumb);

    var body = el('div', 'card__body');
    if (h.score_badge) body.appendChild(el('span', 'badge-score', String(h.score_badge).replace(/\s*-\s*/, ' - ')));
    body.appendChild(el('h3', 'card__title', h.title || ''));
    body.appendChild(el('div', 'card__date', kst(h.published_at) || ''));
    body.appendChild(el('span', 'card__cta', 'YouTube에서 보기 ↗'));
    a.appendChild(body);
    return a;
  }

  function render(data) {
    var meta = data.meta || {};
    var list = (data.highlights || []).slice().sort(function (a, b) {
      return new Date(b.published_at) - new Date(a.published_at);
    });
    $('last-checked').textContent = kst(meta.last_checked_at) || '대기 중';
    $('next-check').textContent = kst(nextEightKst());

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
