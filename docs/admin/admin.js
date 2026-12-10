(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var apiBase = /^\/dev(\/|$)/.test(window.location.pathname) ? '/dev' : '';
  var state = {
    reports: [],
    counts: { total: 0, open: 0, reviewing: 0, resolved: 0 },
    statusFilter: '',
    search: ''
  };

  var STATUS_LABELS = {
    open: '미처리',
    reviewing: '확인 중',
    resolved: '해결 완료'
  };

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function formatKst(iso) {
    if (!iso) return '-';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    try {
      var fmt = new Intl.DateTimeFormat('ko-KR', {
        timeZone: 'Asia/Seoul',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      });
      var parts = {};
      fmt.formatToParts(d).forEach(function (p) { parts[p.type] = p.value; });
      return parts.year + '-' + parts.month + '-' + parts.day + ' ' + parts.hour + ':' + parts.minute + ' KST';
    } catch (e) {
      return iso;
    }
  }

  function showAlert(msg) {
    var box = $('setup-alert');
    if (!box) return;
    if (!msg) {
      box.hidden = true;
      box.textContent = '';
      return;
    }
    box.textContent = msg;
    box.hidden = false;
  }

  function setStatusLine(msg) {
    var line = $('dashboard-status');
    if (line) line.textContent = msg || '';
  }

  function showLoginView() {
    $('login-view').hidden = false;
    $('dashboard-view').hidden = true;
    $('refresh-btn').hidden = true;
    $('logout-btn').hidden = true;
    var pw = $('admin-password');
    if (pw) pw.focus();
  }

  function showDashboardView() {
    $('login-view').hidden = true;
    $('dashboard-view').hidden = false;
    $('refresh-btn').hidden = false;
    $('logout-btn').hidden = false;
  }

  function updateKpis() {
    $('kpi-total').textContent = String(state.counts.total || 0);
    $('kpi-open').textContent = String(state.counts.open || 0);
    $('kpi-reviewing').textContent = String(state.counts.reviewing || 0);
    $('kpi-resolved').textContent = String(state.counts.resolved || 0);
  }

  function renderReports() {
    var listEl = $('report-list');
    var emptyEl = $('empty-state');
    listEl.textContent = '';

    var q = state.search.trim().toLowerCase();
    var filtered = state.reports.filter(function (r) {
      if (state.statusFilter && (r.status || 'open') !== state.statusFilter) return false;
      if (!q) return true;
      var hay = [r.message, r.contact, r.env, r.adminNote, r.pageUrl, r.userAgent].join(' ').toLowerCase();
      return hay.indexOf(q) !== -1;
    });

    if (!filtered.length) {
      emptyEl.hidden = false;
      return;
    }
    emptyEl.hidden = true;

    filtered.forEach(function (report) {
      var status = report.status || 'open';
      var card = el('article', 'report-card');

      var top = el('div', 'report-card__top');
      var badges = el('div', 'report-card__badges');
      badges.appendChild(el('span', 'pill pill--' + status, STATUS_LABELS[status] || status));
      badges.appendChild(el('span', 'pill pill--env', (report.env || 'dev').toUpperCase()));
      top.appendChild(badges);
      top.appendChild(el('span', 'report-card__time', formatKst(report.createdAt)));
      card.appendChild(top);

      card.appendChild(el('p', 'report-card__message', report.message || ''));

      var meta = el('div', 'report-card__meta');
      meta.appendChild(el('span', '', '연락처: ' + (report.contact || '미입력')));
      if (report.screen) meta.appendChild(el('span', '', '화면: ' + report.screen));
      if (report.theme) meta.appendChild(el('span', '', '테마: ' + report.theme));
      if (report.pageUrl) meta.appendChild(el('span', '', '페이지: ' + report.pageUrl));
      if (report.userAgent) meta.appendChild(el('span', '', 'UA: ' + report.userAgent));
      card.appendChild(meta);

      var controls = el('div', 'report-card__controls');
      var select = document.createElement('select');
      select.className = 'status-select';
      select.setAttribute('aria-label', '상태 변경');
      ['open', 'reviewing', 'resolved'].forEach(function (optVal) {
        var opt = document.createElement('option');
        opt.value = optVal;
        opt.textContent = STATUS_LABELS[optVal];
        if (optVal === status) opt.selected = true;
        select.appendChild(opt);
      });

      var noteInput = document.createElement('input');
      noteInput.type = 'text';
      noteInput.className = 'note-input';
      noteInput.placeholder = '관리자 메모 (선택)';
      noteInput.value = report.adminNote || '';

      var saveBtn = el('button', 'btn btn--ghost', '저장');
      saveBtn.type = 'button';

      var delBtn = el('button', 'btn btn--danger', '삭제');
      delBtn.type = 'button';

      function saveUpdate() {
        saveBtn.disabled = true;
        saveBtn.textContent = '저장 중…';
        fetch(apiBase + '/api/admin/reports/' + encodeURIComponent(report.id), {
          method: 'PATCH',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ status: select.value, adminNote: noteInput.value })
        })
          .then(function (res) {
            if (res.status === 401) { showLoginView(); throw new Error('세션이 만료되었습니다.'); }
            return res.json().then(function (d) {
              if (!res.ok) throw new Error(d.message || '저장에 실패했습니다.');
              return d;
            });
          })
          .then(function () {
            setStatusLine('변경사항을 저장했습니다.');
            return loadReports();
          })
          .catch(function (err) {
            setStatusLine(err.message || '저장 중 오류가 발생했습니다.');
          })
          .finally(function () {
            saveBtn.disabled = false;
            saveBtn.textContent = '저장';
          });
      }

      select.addEventListener('change', saveUpdate);
      saveBtn.addEventListener('click', saveUpdate);

      delBtn.addEventListener('click', function () {
        if (!window.confirm('이 버그 리포트를 삭제할까요?')) return;
        delBtn.disabled = true;
        fetch(apiBase + '/api/admin/reports/' + encodeURIComponent(report.id), {
          method: 'DELETE',
          credentials: 'same-origin'
        })
          .then(function (res) {
            if (res.status === 401) { showLoginView(); throw new Error('세션이 만료되었습니다.'); }
            return res.json().then(function (d) {
              if (!res.ok) throw new Error(d.message || '삭제에 실패했습니다.');
              return d;
            });
          })
          .then(function () {
            setStatusLine('리포트를 삭제했습니다.');
            return loadReports();
          })
          .catch(function (err) {
            setStatusLine(err.message || '삭제 중 오류가 발생했습니다.');
            delBtn.disabled = false;
          });
      });

      controls.appendChild(select);
      controls.appendChild(noteInput);
      controls.appendChild(saveBtn);
      controls.appendChild(delBtn);
      card.appendChild(controls);

      listEl.appendChild(card);
    });
  }

  function loadReports() {
    setStatusLine('버그 리포트를 불러오는 중…');
    return fetch(apiBase + '/api/admin/reports', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (res) {
        if (res.status === 401) {
          showLoginView();
          return null;
        }
        return res.json().then(function (data) {
          if (!res.ok) throw new Error(data.message || '리포트를 불러오지 못했습니다.');
          return data;
        });
      })
      .then(function (data) {
        if (!data) return;
        state.reports = data.reports || [];
        state.counts = data.counts || { total: 0, open: 0, reviewing: 0, resolved: 0 };
        updateKpis();
        renderReports();
        setStatusLine('마지막 조회: ' + formatKst(new Date().toISOString()) + ' (총 ' + state.counts.total + '건)');
      })
      .catch(function (err) {
        setStatusLine(err.message || '불러오기 오류가 발생했습니다.');
      });
  }

  function init() {
    fetch(apiBase + '/api/admin/me', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) throw new Error('API_UNAVAILABLE');
        return res.json();
      })
      .then(function (info) {
        var missing = [];
        if (!info.authConfigured) missing.push('• Cloudflare Pages 환경변수 ADMIN_PASSWORD 미설정');
        if (!info.kvConfigured) missing.push('• Cloudflare Pages KV 바인딩 BUG_REPORTS 미연결');
        if (missing.length) {
          showAlert('Cloudflare Pages 초기 설정이 필요합니다:\n' + missing.join('\n') + '\n(레포 루트의 CLOUDFLARE_SETUP.md 가이드를 참고해 주세요.)');
        } else {
          showAlert('');
        }
        if (info.authenticated) {
          showDashboardView();
          loadReports();
        } else {
          showLoginView();
        }
      })
      .catch(function () {
        showAlert('관리자 API(/api/admin/*)에 연결할 수 없습니다.\nGitHub Pages(정적 호스팅)가 아닌 Cloudflare Pages 배포 주소의 /admin 경로로 접속해 주세요.');
        showLoginView();
      });
  }

  $('login-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var pw = $('admin-password').value;
    var errEl = $('login-error');
    var btn = $('login-submit');
    errEl.hidden = true;
    btn.disabled = true;
    btn.textContent = '로그인 중…';

    fetch(apiBase + '/api/admin/login', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: pw })
    })
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok) throw new Error(data.message || '로그인에 실패했습니다.');
          return data;
        });
      })
      .then(function () {
        $('admin-password').value = '';
        showDashboardView();
        loadReports();
      })
      .catch(function (err) {
        errEl.textContent = err.message || '로그인 중 오류가 발생했습니다.';
        errEl.hidden = false;
      })
      .finally(function () {
        btn.disabled = false;
        btn.textContent = '로그인';
      });
  });

  $('logout-btn').addEventListener('click', function () {
    fetch(apiBase + '/api/admin/logout', { method: 'POST', credentials: 'same-origin' })
      .finally(function () {
        state.reports = [];
        showLoginView();
      });
  });

  $('refresh-btn').addEventListener('click', function () {
    loadReports();
  });

  $('filter-tabs').addEventListener('click', function (e) {
    var btn = e.target.closest('.tab');
    if (!btn) return;
    $('filter-tabs').querySelectorAll('.tab').forEach(function (t) {
      t.classList.toggle('is-active', t === btn);
    });
    state.statusFilter = btn.getAttribute('data-status') || '';
    renderReports();
  });

  $('search-input').addEventListener('input', function (e) {
    state.search = e.target.value || '';
    renderReports();
  });

  init();
})();
