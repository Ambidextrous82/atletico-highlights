(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var root = document.documentElement;
  var SVG_NS = 'http://www.w3.org/2000/svg';

  // ---- Environment detection (Cloudflare Pages dev/preview, localhost, or /dev/) ----
  var host = window.location.hostname || '';
  var isDevEnv =
    /(^|\/)dev(\/|$)/.test(window.location.pathname) ||
    host.indexOf('dev.') === 0 ||
    host === 'localhost' ||
    host === '127.0.0.1' ||
    (/\.pages\.dev$/i.test(host) && host.split('.').length >= 4);
  if ($('env-badge') && isDevEnv) {
    $('env-badge').hidden = false;
  }

  var brandReload = $('brand-reload');
  if (brandReload) {
    brandReload.addEventListener('click', function (e) {
      e.preventDefault();
      window.location.reload();
    });
  }

  // Disable pinch-to-zoom across iOS Safari & mobile browsers while keeping 1-finger scroll/swipe smooth
  document.addEventListener('gesturestart', function (e) { e.preventDefault(); }, { passive: false });
  document.addEventListener('gesturechange', function (e) { e.preventDefault(); }, { passive: false });
  document.addEventListener('touchmove', function (e) {
    if (e.touches && e.touches.length > 1) e.preventDefault();
  }, { passive: false });
  var storagePrefix = isDevEnv ? 'dev:' : '';

  // ---- Theme (Broadcast Dark default, prefers-color-scheme support, toggleable to Light) ----
  var saved = null;
  try { saved = localStorage.getItem(storagePrefix + 'theme'); } catch (e) {}
  var systemLight = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
  var currentTheme = saved || (systemLight ? 'light' : 'dark');
  root.setAttribute('data-theme', currentTheme);

  function updateThemeMeta(theme) {
    var metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) {
      metaTheme.setAttribute('content', theme === 'light' ? '#141833' : '#070914');
    }
    var nextLabel = theme === 'light' ? '다크 모드로 전환' : '라이트 모드로 전환';
    var btn = $('theme-toggle');
    if (btn) btn.setAttribute('aria-label', nextLabel);
    var lbl = $('theme-toggle-label');
    if (lbl) lbl.textContent = nextLabel;
  }
  updateThemeMeta(currentTheme);

  $('theme-toggle').addEventListener('click', function () {
    var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem(storagePrefix + 'theme', next); } catch (e) {}
    updateThemeMeta(next);
  });

  // ---- Hide Score (spoiler-free mode, persisted in localStorage) ----
  var hideScore = false;
  try { hideScore = localStorage.getItem(storagePrefix + 'hide-score') === '1'; } catch (e) {}
  var scoreHideToggleBtn = $('score-hide-toggle');

  function maskTitleScore(rawTitle) {
    var t = String(rawTitle || '');
    if (!hideScore || !t) return t;
    // Strip goalscorer segment (e.g. "| ⚽ Copete (OG) & Grimaldo")
    t = t.replace(/\s*[\|｜]\s*⚽[^\|｜]*(?=[\|｜]|$)/g, ' ');
    // Replace match scores (0-12) with "vs" without touching seasons like 26/27 or 25-26
    // Use ES3-safe capture instead of ES2018 lookbehind for iOS <=16.3 Safari compatibility.
    t = t.replace(/(^|[^\d])(?:[0-9]|1[0-2])\s*-\s*(?:[0-9]|1[0-2])(?!\d)/g, '$1vs');
    return t.replace(/\s+/g, ' ').trim();
  }

  function applyHideScoreState(on) {
    hideScore = Boolean(on);
    root.setAttribute('data-hide-score', hideScore ? 'true' : 'false');
    if (scoreHideToggleBtn) {
      scoreHideToggleBtn.setAttribute('aria-checked', hideScore ? 'true' : 'false');
    }
    var titles = document.querySelectorAll('.card__title[data-raw-title]');
    titles.forEach(function (node) {
      var raw = node.getAttribute('data-raw-title') || '';
      var display = maskTitleScore(raw);
      node.textContent = display;
      var parentCard = node.closest('.card');
      if (parentCard) {
        parentCard.setAttribute('aria-label', (display || '하이라이트') + ' - YouTube에서 보기');
      }
    });
  }
  applyHideScoreState(hideScore);

  if (scoreHideToggleBtn) {
    scoreHideToggleBtn.addEventListener('click', function () {
      var next = !hideScore;
      try { localStorage.setItem(storagePrefix + 'hide-score', next ? '1' : '0'); } catch (e) {}
      applyHideScoreState(next);
      closeAllMenus();
      showToast(next ? '스코어가 숨겨졌습니다.' : '스코어가 표시됩니다.');
    });
  }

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
      var s3 = svgEl('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
      s3.appendChild(svgEl('path', { d: 'M6.5 6.8L8.3 3.2L10.8 5.1L12 2.4L13.2 5.1L15.7 3.2L17.5 6.8Z', fill: '#F2C97D' }));
      s3.appendChild(svgEl('path', { d: 'M4.5 8.2H8.4V10.1H6.6C6.9 14.1 9.2 16.5 11.7 17.5C8.1 17.7 5.2 14.5 4.5 8.2Z', fill: '#F2C97D' }));
      s3.appendChild(svgEl('path', { d: 'M19.5 8.2H15.6V10.1H17.4C17.1 14.1 14.8 16.5 12.3 17.5C15.9 17.7 18.8 14.5 19.5 8.2Z', fill: '#FFFFFF', opacity: '0.92' }));
      s3.appendChild(svgEl('path', { d: 'M8.9 8.6H12.1V15.4C10.4 16.5 9.2 16.2 8.9 14.3V8.6Z', fill: '#FFFFFF' }));
      s3.appendChild(svgEl('path', { d: 'M12.6 8.6H15.2C15.1 13.7 13.4 17.3 9.4 18.8C11.4 16.4 12.4 13.1 12.6 8.6Z', fill: '#F2C97D' }));
      s3.appendChild(svgEl('path', { d: 'M8.8 19.1C11.4 19.1 14.2 17.3 15.6 13.6C15.8 18.4 13.6 21.3 10.6 21.3C9.6 21.3 8.9 20.5 8.8 19.1Z', fill: '#FFFFFF' }));
      span.appendChild(s3);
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
  function detectChannel(h) {
    var t = String((h && h.title) || '');
    if (/SPOTV/i.test(t)) {
      return { key: 'spotv', label: 'SPOTV', cls: 'badge-channel--spotv', priority: 1 };
    }
    if (/^\s*\[(?:라리가|La\s*Liga)\]|쿠팡|2분\s*하이라이트|2-Minute\s*Highlights|주요\s*장면/i.test(t)) {
      var isPlayerClip = /주요\s*장면|(?:Lee\s+Kang-?in|Juli[aá]n\s+[AÁ]lvarez|Lamine\s+Yamal|이강인)\s*(?:Highlights?|주요\s*장면)/i.test(t);
      return { key: 'coupang', label: '쿠팡플레이', cls: 'badge-channel--coupang', priority: isPlayerClip ? 3 : 2 };
    }
    return { key: 'official', label: '공식', cls: 'badge-channel--official', priority: 4 };
  }

  function extractMatchupTitle(rawTitle) {
    var t = String(rawTitle || '').trim();
    t = t.replace(/\s*[\|｜].*$/, '').trim();
    t = t.replace(/^(?:\s*\[[^\]]+\]\s*)+/, '').trim();
    t = t.replace(/^\s*(?:Round\s*\d+|\d+R|MD\d+|J\d+)\s+/i, '').trim();
    t = t.replace(/⚽.*$/, '').trim();
    t = t.replace(/(^|[^\d])\d{1,2}\s*-\s*\d{1,2}(?!\d)/g, '$1 vs ');
    for (var i = 0; i < 4; i += 1) {
      var next = t.replace(
        /\s*(?:\d+\s*(?:분|-?Minute)\s*(?:하이라이트|Highlights?)|하이라이트|Highlights?|주요\s*장면|Resumen|이강인|Lee\s+Kang-?in|Juli[aá]n\s+[AÁ]lvarez|Lamine\s+Yamal)\s*$/i,
        ''
      ).replace(/[\s\-–—·:.,]+$/, '').trim();
      if (next === t) break;
      t = next;
    }
    t = t.replace(/\s+vs\.?\s+/gi, ' vs ').replace(/\s+/g, ' ').trim();
    return t || String(rawTitle || '경기 하이라이트');
  }

  function pickGroupTitle(items, matchLabel) {
    if (matchLabel) return matchLabel;
    // Fallback when ESPN match_label is unavailable: prefer Korean matchup title.
    for (var i = 0; i < items.length; i += 1) {
      var cand = extractMatchupTitle(items[i].title);
      if (cand && /[가-힣]/.test(cand)) return cand;
    }
    return extractMatchupTitle(items[0] && items[0].title);
  }

  function groupMatchKey(h) {
    if (h && h.match_id) return String(h.match_id);
    var day = String((h && (h.kickoff_at || h.published_at)) || '').slice(0, 10);
    var comp = String((h && h.competition) || 'any').toLowerCase().replace(/[^a-z0-9]+/g, '');
    if (day) return 'date:' + day + ':' + comp;
    return 'vid:' + String((h && h.video_id) || Math.random());
  }

  function groupHighlightsByMatch(list) {
    var map = {};
    var groups = [];
    list.forEach(function (h) {
      var key = groupMatchKey(h);
      if (!map[key]) {
        map[key] = {
          key: key,
          competition: h.competition || null,
          score_badge: h.score_badge || null,
          match_label: h.match_label || null,
          sortTime: h.kickoff_at || h.published_at || '',
          items: []
        };
        groups.push(map[key]);
      }
      var g = map[key];
      if (!g.competition && h.competition) g.competition = h.competition;
      if (!g.score_badge && h.score_badge) g.score_badge = h.score_badge;
      if (!g.match_label && h.match_label) g.match_label = h.match_label;
      var t = h.kickoff_at || h.published_at || '';
      if (t > g.sortTime) g.sortTime = t;
      g.items.push(h);
    });

    groups.forEach(function (g) {
      g.items.sort(function (a, b) {
        var pa = detectChannel(a).priority;
        var pb = detectChannel(b).priority;
        if (pa !== pb) return pa - pb;
        return new Date(b.published_at) - new Date(a.published_at);
      });
      g.title = pickGroupTitle(g.items, g.match_label);
    });

    groups.sort(function (a, b) {
      return new Date(b.sortTime) - new Date(a.sortTime);
    });
    return groups;
  }

  function card(h) {
    var id = encodeURIComponent(h.video_id);
    var ch = detectChannel(h);
    var rawTitle = h.title || '';
    var displayTitle = maskTitleScore(rawTitle);
    var a = el('a', 'card');
    a.href = 'https://www.youtube.com/watch?v=' + id;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.setAttribute('aria-label', (displayTitle || '하이라이트') + ' - YouTube에서 보기');

    var thumb = el('div', 'card__thumb');
    var img = document.createElement('img');
    var thumbCandidates = [
      'https://i.ytimg.com/vi/' + id + '/maxresdefault.jpg',
      'https://i.ytimg.com/vi/' + id + '/sddefault.jpg',
      'https://i.ytimg.com/vi/' + id + '/hqdefault.jpg'
    ];
    var thumbIdx = 0;
    function tryNextThumb() {
      thumbIdx += 1;
      if (thumbIdx < thumbCandidates.length) {
        img.src = thumbCandidates[thumbIdx];
      }
    }
    img.addEventListener('error', tryNextThumb);
    img.addEventListener('load', function () {
      if (img.naturalWidth && img.naturalWidth <= 120) tryNextThumb();
    });
    img.src = thumbCandidates[0];
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    thumb.appendChild(img);
    thumb.appendChild(el('span', 'ext-icon', '↗'));
    if (h.duration) thumb.appendChild(el('span', 'badge-duration', h.duration));
    a.appendChild(thumb);

    var body = el('div', 'card__body');
    var metaRow = el('div', 'card__meta-row');
    metaRow.appendChild(el('span', 'badge-channel ' + ch.cls, ch.label));
    body.appendChild(metaRow);
    var titleEl = el('h3', 'card__title', displayTitle);
    titleEl.setAttribute('data-raw-title', rawTitle);
    body.appendChild(titleEl);
    body.appendChild(el('div', 'card__date', kst(h.published_at) || ''));
    a.appendChild(body);
    return a;
  }

  function matchSection(group) {
    var sec = el('section', 'match-section');
    var header = el('div', 'match-section__header');
    var topRow = el('div', 'match-section__top');
    var badges = el('div', 'match-section__badges');
    if (group.competition) badges.appendChild(compBadge(group.competition));
    if (group.score_badge) {
      badges.appendChild(el('span', 'badge-score', String(group.score_badge).replace(/\s*-\s*/, ' - ')));
    }
    topRow.appendChild(badges);

    var isMulti = group.items.length > 1;
    var counter = null;
    if (isMulti) {
      counter = el('span', 'match-section__counter', '1 / ' + group.items.length);
      topRow.appendChild(counter);
    }
    header.appendChild(topRow);
    header.appendChild(el('h2', 'match-section__title', group.title));
    sec.appendChild(header);

    var track = el('div', isMulti ? 'match-track' : 'match-track match-track--single');
    var cards = group.items.map(function (h) {
      var c = card(h);
      track.appendChild(c);
      return c;
    });
    sec.appendChild(track);

    if (isMulti) {
      var dotsWrap = el('div', 'match-dots');
      var dots = cards.map(function (c, idx) {
        var dot = el('button', idx === 0 ? 'match-dot is-active' : 'match-dot');
        dot.type = 'button';
        dot.setAttribute('aria-label', (idx + 1) + '번 영상 보기');
        dot.addEventListener('click', function () {
          track.scrollTo({ left: c.offsetLeft, behavior: 'smooth' });
        });
        dotsWrap.appendChild(dot);
        return dot;
      });
      sec.appendChild(dotsWrap);

      var rafId = null;
      track.addEventListener('scroll', function () {
        if (rafId) return;
        rafId = window.requestAnimationFrame(function () {
          rafId = null;
          var sl = track.scrollLeft;
          var bestIdx = 0;
          var bestDist = Infinity;
          for (var i = 0; i < cards.length; i += 1) {
            var dist = Math.abs(cards[i].offsetLeft - sl);
            if (dist < bestDist) {
              bestDist = dist;
              bestIdx = i;
            }
          }
          dots.forEach(function (d, i) { d.classList.toggle('is-active', i === bestIdx); });
          if (counter) counter.textContent = (bestIdx + 1) + ' / ' + cards.length;
        });
      }, { passive: true });
    }
    return sec;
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
        '공식 채널 · 쿠팡플레이 · SPOTV의 경기 하이라이트 영상들이 자동으로 모여 이곳에 표시됩니다.';
      return;
    }
    $('empty').hidden = true;
    grid.hidden = false;
    var groups = groupHighlightsByMatch(list);
    groups.forEach(function (g) { grid.appendChild(matchSection(g)); });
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

  // ---- Smart install banner & guide modal (hidden when standalone) ----
  var standalone = window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
  var dismissed = false;
  try { dismissed = localStorage.getItem(storagePrefix + 'install-dismissed') === '1'; } catch (e) {}
  var deferredInstallPrompt = window.__deferredInstallPrompt || null;

  var ua = navigator.userAgent || '';
  var isIos = /iPhone|iPad|iPod/i.test(ua);
  var isAndroid = /Android/i.test(ua);
  var isMobile = isIos || isAndroid;
  var isKakaoInApp = /KAKAOTALK/i.test(ua);

  var installBanner = $('install-banner');
  var installText = $('install-text');
  var installAction = $('install-action');
  var installModal = $('install-modal');
  var installModalClose = $('install-modal-close');
  var installModalDesc = $('install-modal-desc');
  var installSteps = $('install-steps');
  var installOpenChromeBtn = $('install-open-chrome');

  function openDialog(dlg) {
    if (!dlg) return;
    if (typeof dlg.showModal === 'function') dlg.showModal();
    else dlg.setAttribute('open', '');
  }
  function closeDialog(dlg) {
    if (!dlg) return;
    if (typeof dlg.close === 'function') dlg.close();
    else dlg.removeAttribute('open');
  }

  function openExternalChrome() {
    var cleanUrl = window.location.href.replace(/^https?:\/\//i, '');
    window.location.href = 'intent://' + cleanUrl + '#Intent;scheme=https;package=com.android.chrome;end';
  }

  function populateInstallGuide() {
    if (!installSteps) return;
    installSteps.textContent = '';
    var steps = [];
    if (isKakaoInApp && isAndroid) {
      if (installModalDesc) installModalDesc.textContent = '카카오톡 내 브라우저에서는 홈 화면 추가가 제한됩니다. Chrome에서 열면 바로 앱으로 설치할 수 있어요.';
      steps = [
        '아래 "Chrome에서 열기" 버튼을 누르거나, 카카오톡 화면 우측 하단 메뉴에서 "다른 브라우저로 열기"를 선택하세요.',
        'Chrome이 열리면 상단 "앱 설치" 버튼 또는 브라우저 메뉴의 "홈 화면에 추가"를 눌러 설치하세요.'
      ];
      if (installOpenChromeBtn) installOpenChromeBtn.hidden = false;
    } else if (isKakaoInApp && isIos) {
      if (installModalDesc) installModalDesc.textContent = '카카오톡 내 브라우저에서는 홈 화면 추가가 제한됩니다. Safari로 이동해 설치해 주세요.';
      steps = [
        '카카오톡 화면 우측 하단의 외부 브라우저 열기(Safari) 버튼을 누르세요.',
        'Safari 하단 공유 버튼(⎙)을 누른 뒤 "홈 화면에 추가"를 선택하면 앱처럼 실행됩니다.'
      ];
      if (installOpenChromeBtn) installOpenChromeBtn.hidden = true;
    } else if (isIos) {
      if (installModalDesc) installModalDesc.textContent = 'Safari에서 홈 화면에 추가하면 전체 화면 앱처럼 바로 열 수 있습니다.';
      steps = [
        'Safari 화면 하단의 공유 버튼(⎙)을 누르세요.',
        '아래로 스크롤해 "홈 화면에 추가"를 선택하고 오른쪽 위 "추가"를 누르세요.'
      ];
      if (installOpenChromeBtn) installOpenChromeBtn.hidden = true;
    } else {
      if (installModalDesc) installModalDesc.textContent = '이미 설치되어 있거나 자동 설치 팝업이 제한된 경우 브라우저 메뉴에서 직접 추가할 수 있습니다.';
      steps = [
        'Chrome 등 브라우저의 상단(또는 하단) 주소창 옆 메뉴를 여세요.',
        '"앱 설치" 또는 "홈 화면에 추가"를 선택하면 홈 화면 아이콘이 생성됩니다.'
      ];
      if (installOpenChromeBtn) installOpenChromeBtn.hidden = true;
    }
    steps.forEach(function (s) {
      var li = document.createElement('li');
      li.textContent = s;
      installSteps.appendChild(li);
    });
  }

  function triggerInstallAction() {
    var promptEvent = deferredInstallPrompt || window.__deferredInstallPrompt || null;
    if (promptEvent) {
      deferredInstallPrompt = null;
      window.__deferredInstallPrompt = null;
      promptEvent.prompt();
      promptEvent.userChoice.then(function (choice) {
        if (choice && choice.outcome === 'accepted') {
          if (installBanner) installBanner.hidden = true;
        }
      });
      return;
    }
    if (isKakaoInApp && isAndroid) {
      openExternalChrome();
      return;
    }
    populateInstallGuide();
    openDialog(installModal);
  }

  function configureInstallBanner() {
    if (standalone) {
      if (installBanner) installBanner.hidden = true;
      return;
    }
    if (dismissed || !installBanner || !installText || !installAction) return;

    var promptEvent = deferredInstallPrompt || window.__deferredInstallPrompt || null;
    if (promptEvent) {
      installText.textContent = '홈 화면에 추가해 앱처럼 보세요';
      installAction.textContent = '앱 설치';
      installAction.hidden = false;
      installBanner.hidden = false;
    } else if (isKakaoInApp && isAndroid) {
      installText.textContent = 'Chrome에서 앱으로 바로 설치하세요';
      installAction.textContent = 'Chrome 열기';
      installAction.hidden = false;
      installBanner.hidden = false;
    } else if (isMobile) {
      installText.textContent = '홈 화면에 추가해 앱처럼 보세요';
      installAction.textContent = '설치 방법';
      installAction.hidden = false;
      installBanner.hidden = false;
    }
  }

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferredInstallPrompt = e;
    window.__deferredInstallPrompt = e;
    configureInstallBanner();
  });

  window.addEventListener('appinstalled', function () {
    deferredInstallPrompt = null;
    window.__deferredInstallPrompt = null;
    if (installBanner) installBanner.hidden = true;
  });

  configureInstallBanner();

  if (installAction) {
    installAction.addEventListener('click', triggerInstallAction);
  }
  if (installOpenChromeBtn) {
    installOpenChromeBtn.addEventListener('click', openExternalChrome);
  }
  if (installModalClose) {
    installModalClose.addEventListener('click', function () { closeDialog(installModal); });
  }
  if (installModal) {
    installModal.addEventListener('click', function (e) {
      if (e.target === installModal) closeDialog(installModal);
    });
  }
  $('install-close').addEventListener('click', function () {
    if (installBanner) installBanner.hidden = true;
    try { localStorage.setItem(storagePrefix + 'install-dismissed', '1'); } catch (e) {}
  });

  // ---- Bug report modal (In-app feedback without login) ----
  var bugToggle = $('bug-toggle');
  var bugModal = $('bug-modal');
  var modalClose = $('modal-close');
  var bugForm = $('bug-form');
  var modalStatus = $('modal-status');
  var modalSubmit = $('modal-submit');

  function closeModal() {
    if (!bugModal) return;
    if (typeof bugModal.close === 'function') {
      bugModal.close();
    } else {
      bugModal.removeAttribute('open');
    }
    if (modalStatus) modalStatus.hidden = true;
  }

  if (bugToggle && bugModal) {
    bugToggle.addEventListener('click', function () {
      if (typeof bugModal.showModal === 'function') {
        bugModal.showModal();
      } else {
        bugModal.setAttribute('open', '');
      }
      var c = $('bug-content');
      if (c) c.focus();
    });
  }

  if (modalClose) {
    modalClose.addEventListener('click', closeModal);
  }
  if (bugModal) {
    bugModal.addEventListener('click', function (e) {
      if (e.target === bugModal) closeModal();
    });
  }

  if (bugForm) {
    bugForm.addEventListener('submit', function (e) {
      e.preventDefault();
      var contentEl = $('bug-content');
      var contactEl = $('bug-contact');
      var message = (contentEl ? contentEl.value : '').trim();
      var contact = (contactEl ? contactEl.value : '').trim();
      if (!message) return;

      if (modalSubmit) {
        modalSubmit.disabled = true;
        modalSubmit.textContent = '전송 중…';
      }
      if (modalStatus) modalStatus.hidden = true;

      var payload = {
        message: message,
        contact: contact || '미입력',
        env: isDevEnv ? 'dev' : 'prod',
        pageUrl: window.location.href,
        userAgent: navigator.userAgent,
        screenWidth: window.innerWidth,
        screenHeight: window.innerHeight,
        theme: root.getAttribute('data-theme') || 'dark',
        submittedAt: new Date().toISOString()
      };

      var apiBase = /^\/dev(\/|$)/.test(window.location.pathname) ? '/dev' : '';
      fetch(apiBase + '/api/bug-reports', {
        method: 'POST',
        headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok) {
            throw new Error(data.message || '접수 서버에 연결하지 못했습니다. (HTTP ' + res.status + ')');
          }
          return data;
        });
      })
      .then(function () {
        if (modalStatus) {
          modalStatus.className = 'modal__status modal__status--success';
          modalStatus.textContent = '소중한 의견 감사합니다! 정상 접수되었습니다.';
          modalStatus.hidden = false;
        }
        if (bugForm) bugForm.reset();
        setTimeout(function () {
          closeModal();
          if (modalSubmit) {
            modalSubmit.disabled = false;
            modalSubmit.textContent = '제출하기';
          }
        }, 1600);
      })
      .catch(function (err) {
        if (modalStatus) {
          modalStatus.className = 'modal__status modal__status--error';
          modalStatus.textContent = err.message || '전송에 실패했습니다. 잠시 후 다시 시도해 주세요.';
          modalStatus.hidden = false;
        }
        if (modalSubmit) {
          modalSubmit.disabled = false;
          modalSubmit.textContent = '제출하기';
        }
      });
    });
  }

  // ---- Toast helper ----
  var toastTimer = null;
  function showToast(msg) {
    var t = $('toast');
    if (!t) return;
    t.textContent = msg;
    t.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, 2200);
  }

  // ---- Topbar Popover Menus (Share + More) ----
  var menus = [
    { btn: $('share-toggle'), menu: $('share-menu') },
    { btn: $('more-toggle'), menu: $('more-menu') }
  ];

  function closeAllMenus() {
    menus.forEach(function (m) {
      if (m.menu) m.menu.hidden = true;
      if (m.btn) m.btn.setAttribute('aria-expanded', 'false');
    });
  }

  menus.forEach(function (entry) {
    if (!entry.btn || !entry.menu) return;
    entry.btn.addEventListener('click', function (e) {
      e.stopPropagation();
      var willOpen = entry.menu.hidden;
      closeAllMenus();
      if (willOpen) {
        entry.menu.hidden = false;
        entry.btn.setAttribute('aria-expanded', 'true');
      }
    });
    entry.menu.addEventListener('click', function (e) { e.stopPropagation(); });
  });

  document.addEventListener('click', closeAllMenus);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeAllMenus();
  });

  if ($('theme-toggle')) {
    $('theme-toggle').addEventListener('click', closeAllMenus);
  }
  if ($('bug-toggle')) {
    $('bug-toggle').addEventListener('click', closeAllMenus);
  }

  // ---- Share Actions (1: Link Copy, 2: KakaoTalk SDK Feed CTA, 3: Native Share) ----
  var KAKAO_JS_KEY = '39fe99ffcb13666d7d7d65a8bb715f62';
  var shareOrigin = 'https://atletico-highlights.pages.dev';
  var shareUrl = shareOrigin + '/';

  function copyLink(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return false; });
    }
    return Promise.resolve(false);
  }

  function legacyCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) {
      return false;
    }
  }

  var shareLinkBtn = $('share-link');
  if (shareLinkBtn) {
    shareLinkBtn.addEventListener('click', function () {
      closeAllMenus();
      copyLink(shareUrl).then(function (ok) {
        if (!ok) ok = legacyCopy(shareUrl);
        showToast(ok ? '✓ 링크가 복사되었습니다!' : '링크: ' + shareUrl);
      });
    });
  }

  var shareKakaoBtn = $('share-kakao');
  if (shareKakaoBtn) {
    shareKakaoBtn.addEventListener('click', function () {
      closeAllMenus();
      var isDevPath = /^\/dev(\/|$)/.test(window.location.pathname);
      var bannerUrl = shareOrigin + (isDevPath ? '/dev' : '') + '/icons/og-banner.png?v=3';

      try {
        if (window.Kakao) {
          if (!window.Kakao.isInitialized()) {
            window.Kakao.init(KAKAO_JS_KEY);
          }
          window.Kakao.Share.sendDefault({
            objectType: 'feed',
            content: {
              title: 'Atleti Highlights',
              description: '아틀레티코 마드리드 공식 채널 · 쿠팡플레이 · SPOTV 공식 하이라이트 영상들을 한곳에',
              imageUrl: bannerUrl,
              imageWidth: 1200,
              imageHeight: 630,
              link: {
                mobileWebUrl: shareUrl,
                webUrl: shareUrl
              }
            },
            buttons: [
              {
                title: '하이라이트 보기',
                link: {
                  mobileWebUrl: shareUrl,
                  webUrl: shareUrl
                }
              }
            ]
          });
          return;
        }
      } catch (err) {
        // Fall through to link copy fallback
      }

      copyLink(shareUrl).then(function (ok) {
        if (!ok) ok = legacyCopy(shareUrl);
        showToast('카카오톡 SDK를 불러오지 못해 링크를 복사했습니다.');
      });
    });
  }

  var shareNativeBtn = $('share-native');
  if (shareNativeBtn && navigator.share) {
    shareNativeBtn.hidden = false;
    shareNativeBtn.addEventListener('click', function () {
      closeAllMenus();
      navigator.share({
        title: 'Atleti Highlights',
        text: '아틀레티코 마드리드 공식 하이라이트 영상들을 한곳에',
        url: shareUrl
      }).catch(function () {});
    });
  }

  // ---- Silent pull to refresh ----
  var startX = 0;
  var startY = 0;
  var pullDist = 0;
  var isPulling = false;
  var isRefreshing = false;

  window.addEventListener('touchstart', function (e) {
    if (window.scrollY === 0 && e.touches.length === 1 && !isRefreshing) {
      startX = e.touches[0].pageX;
      startY = e.touches[0].pageY;
      isPulling = true;
      pullDist = 0;
    }
  }, { passive: true });

  window.addEventListener('touchmove', function (e) {
    if (!isPulling || isRefreshing || window.scrollY > 0) return;
    var dx = Math.abs(e.touches[0].pageX - startX);
    var diff = e.touches[0].pageY - startY;
    if (dx > Math.abs(diff)) {
      isPulling = false;
      pullDist = 0;
      return;
    }
    if (diff > 0) pullDist = diff;
  }, { passive: true });

  window.addEventListener('touchend', function () {
    if (!isPulling) return;
    isPulling = false;
    if (pullDist >= 60 && !isRefreshing) {
      isRefreshing = true;
      load().then(function () {
        isRefreshing = false;
      });
    }
    pullDist = 0;
  });

  // ---- Service worker & Web Push notifications ----
  var swRegistrationPromise = null;
  function getSwRegistration() {
    if (!('serviceWorker' in navigator)) return Promise.resolve(null);
    if (!swRegistrationPromise) {
      swRegistrationPromise = navigator.serviceWorker
        .register('./sw.js')
        .then(function () { return navigator.serviceWorker.ready; })
        .catch(function () { return null; });
    }
    return swRegistrationPromise;
  }

  function urlBase64ToUint8Array(base64String) {
    var padding = '='.repeat((4 - (base64String.length % 4)) % 4);
    var base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
    var raw = window.atob(base64);
    var output = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i += 1) {
      output[i] = raw.charCodeAt(i);
    }
    return output;
  }

  var pushToggleBtn = $('push-toggle');
  var cachedVapidPublicKey = null;

  function setPushToggleState(enabled) {
    if (!pushToggleBtn) return;
    pushToggleBtn.setAttribute('aria-checked', enabled ? 'true' : 'false');
  }

  function fetchPushPublicKey() {
    if (cachedVapidPublicKey) return Promise.resolve(cachedVapidPublicKey);
    return fetch('./api/push/config', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && d.configured && d.publicKey) {
          cachedVapidPublicKey = d.publicKey;
          return d.publicKey;
        }
        return null;
      })
      .catch(function () { return null; });
  }

  function syncPushToggleState() {
    if (!pushToggleBtn || !('PushManager' in window)) return;
    getSwRegistration().then(function (reg) {
      if (!reg || !reg.pushManager) return;
      return reg.pushManager.getSubscription().then(function (sub) {
        setPushToggleState(Boolean(sub) && Notification.permission === 'granted');
      });
    }).catch(function () {});
  }

  if (pushToggleBtn) {
    pushToggleBtn.addEventListener('click', function () {
      if (isKakaoInApp) {
        closeAllMenus();
        showToast('카카오톡 내에서는 알림 설정이 제한됩니다. Chrome에서 열어 주세요.');
        return;
      }
      if (isIos && !standalone) {
        closeAllMenus();
        showToast('아이폰은 홈 화면에 앱을 추가한 뒤 앱 안에서 알림을 켜 주세요.');
        return;
      }
      if (!('Notification' in window) || !('PushManager' in window) || !('serviceWorker' in navigator)) {
        closeAllMenus();
        showToast('이 브라우저에서는 푸시 알림을 지원하지 않습니다.');
        return;
      }

      var isCurrentlyOn = pushToggleBtn.getAttribute('aria-checked') === 'true';
      pushToggleBtn.setAttribute('aria-busy', 'true');

      getSwRegistration()
        .then(function (reg) {
          if (!reg || !reg.pushManager) throw new Error('SW_UNAVAILABLE');
          return reg.pushManager.getSubscription().then(function (existing) {
            if (isCurrentlyOn && existing) {
              var ep = existing.endpoint;
              return existing.unsubscribe().then(function () {
                return fetch('./api/push/unsubscribe', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ endpoint: ep })
                }).catch(function () {});
              }).then(function () {
                setPushToggleState(false);
                closeAllMenus();
                showToast('푸시 알림이 꺼졌습니다.');
              });
            }

            if (Notification.permission === 'denied') {
              closeAllMenus();
              showToast('알림 권한이 차단되어 있습니다. 브라우저 사이트 설정에서 허용해 주세요.');
              return;
            }

            return Notification.requestPermission().then(function (perm) {
              if (perm !== 'granted') {
                setPushToggleState(false);
                closeAllMenus();
                showToast('알림 권한이 허용되지 않았습니다.');
                return;
              }
              return fetchPushPublicKey().then(function (pubKey) {
                if (!pubKey) throw new Error('PUSH_NOT_CONFIGURED');
                var subPromise = existing
                  ? Promise.resolve(existing)
                  : reg.pushManager.subscribe({
                      userVisibleOnly: true,
                      applicationServerKey: urlBase64ToUint8Array(pubKey)
                    });
                return subPromise.then(function (sub) {
                  return fetch('./api/push/subscribe', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                      subscription: sub.toJSON(),
                      env: isDevEnv ? 'dev' : 'prod'
                    })
                  }).then(function (res) {
                    if (!res.ok) throw new Error('SUBSCRIBE_FAILED');
                    setPushToggleState(true);
                    closeAllMenus();
                    showToast('새 경기 하이라이트 푸시 알림이 켜졌습니다!');
                  });
                });
              });
            });
          });
        })
        .catch(function () {
          closeAllMenus();
          showToast('푸시 알림 설정 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.');
        })
        .finally(function () {
          pushToggleBtn.removeAttribute('aria-busy');
        });
    });
  }

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      getSwRegistration().then(syncPushToggleState);
    });
  }
})();
