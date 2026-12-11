import test from "node:test";
import assert from "node:assert/strict";

import { onRequestPost as postBugReport } from "../functions/api/bug-reports.js";
import { onRequestPost as postLogin } from "../functions/api/admin/login.js";
import { onRequestPost as postLogout } from "../functions/api/admin/logout.js";
import { onRequestGet as getMe } from "../functions/api/admin/me.js";
import { onRequestGet as getReports } from "../functions/api/admin/reports.js";
import {
  onRequestPatch as patchReport,
  onRequestDelete as deleteReport,
} from "../functions/api/admin/reports/[id].js";

function createMockKV() {
  const store = new Map();
  return {
    async put(key, value, opts = {}) {
      store.set(key, { value: String(value), metadata: opts.metadata || null });
    },
    async get(key, opts = {}) {
      const entry = store.get(key);
      if (!entry) return null;
      return opts.type === "json" ? JSON.parse(entry.value) : entry.value;
    },
    async delete(key) {
      store.delete(key);
    },
    async list({ prefix = "", limit = 1000 } = {}) {
      const keys = [...store.entries()]
        .filter(([k]) => k.startsWith(prefix))
        .sort(([a], [b]) => a.localeCompare(b))
        .slice(0, limit)
        .map(([name, entry]) => ({ name, metadata: entry.metadata }));
      return { keys, list_complete: true };
    },
  };
}

function makeReq(path, { method = "GET", body = undefined, cookie = "" } = {}) {
  const headers = new Headers();
  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (cookie) headers.set("Cookie", cookie);
  return new Request(`https://dev.atletico-highlights.pages.dev${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

function extractCookie(res) {
  const setCookie = res.headers.get("Set-Cookie") || "";
  return setCookie.split(";")[0];
}

test("unconfigured KV and ADMIN_PASSWORD return 503 and diagnostic /me flags", async () => {
  const env = {};
  const meRes = await getMe({ request: makeReq("/api/admin/me"), env });
  assert.equal(meRes.status, 200);
  const me = await meRes.json();
  assert.deepEqual(me, { authenticated: false, authConfigured: false, kvConfigured: false });

  const bugRes = await postBugReport({
    request: makeReq("/api/bug-reports", { method: "POST", body: { message: "test" } }),
    env,
  });
  assert.equal(bugRes.status, 503);

  const loginRes = await postLogin({
    request: makeReq("/api/admin/login", { method: "POST", body: { password: "pw" } }),
    env,
  });
  assert.equal(loginRes.status, 503);
});

test("admin endpoints reject unauthenticated requests with 401", async () => {
  const env = { ADMIN_PASSWORD: "super-secret-password", BUG_REPORTS: createMockKV() };

  const r1 = await getReports({ request: makeReq("/api/admin/reports"), env });
  assert.equal(r1.status, 401);

  const r2 = await patchReport({
    request: makeReq("/api/admin/reports/abc", { method: "PATCH", body: { status: "resolved" } }),
    env,
    params: { id: "abc" },
  });
  assert.equal(r2.status, 401);

  const r3 = await deleteReport({
    request: makeReq("/api/admin/reports/abc", { method: "DELETE" }),
    env,
    params: { id: "abc" },
  });
  assert.equal(r3.status, 401);
});

test("full bug report + admin login/list/update/delete/logout lifecycle", async () => {
  const env = { ADMIN_PASSWORD: "atleti-admin-2026", BUG_REPORTS: createMockKV() };

  // 1. Empty message rejected
  const badRes = await postBugReport({
    request: makeReq("/api/bug-reports", { method: "POST", body: { message: "   " } }),
    env,
  });
  assert.equal(badRes.status, 400);

  // 2. Submit two bug reports publicly (no login required)
  const submit1 = await postBugReport({
    request: makeReq("/api/bug-reports", {
      method: "POST",
      body: { message: "스코어 배지 오류", contact: "fan@example.com", env: "dev", screenWidth: 390, screenHeight: 844 },
    }),
    env,
  });
  assert.equal(submit1.status, 201);
  const s1 = await submit1.json();
  assert.ok(s1.id);

  const submit2 = await postBugReport({
    request: makeReq("/api/bug-reports", {
      method: "POST",
      body: { message: "썸네일 로딩 지연", env: "dev" },
    }),
    env,
  });
  assert.equal(submit2.status, 201);
  const s2 = await submit2.json();

  // 3. Wrong password returns 401
  const wrongLogin = await postLogin({
    request: makeReq("/api/admin/login", { method: "POST", body: { password: "wrong" } }),
    env,
  });
  assert.equal(wrongLogin.status, 401);

  // 4. Correct password returns signed HttpOnly Secure SameSite=Strict cookie
  const okLogin = await postLogin({
    request: makeReq("/api/admin/login", { method: "POST", body: { password: "atleti-admin-2026" } }),
    env,
  });
  assert.equal(okLogin.status, 200);
  const setCookieHeader = okLogin.headers.get("Set-Cookie") || "";
  assert.match(setCookieHeader, /HttpOnly/i);
  assert.match(setCookieHeader, /Secure/i);
  assert.match(setCookieHeader, /SameSite=Strict/i);
  const cookie = extractCookie(okLogin);

  // 5. /me confirms authenticated
  const meRes = await getMe({ request: makeReq("/api/admin/me", { cookie }), env });
  const me = await meRes.json();
  assert.deepEqual(me, { authenticated: true, authConfigured: true, kvConfigured: true });

  // 6. List reports returns both reports with accurate counts
  const listRes = await getReports({ request: makeReq("/api/admin/reports", { cookie }), env });
  assert.equal(listRes.status, 200);
  const listed = await listRes.json();
  assert.equal(listed.reports.length, 2);
  assert.deepEqual(listed.counts, { total: 2, open: 2, reviewing: 0, resolved: 0 });

  // 7. Patch status & admin note
  const patchRes = await patchReport({
    request: makeReq(`/api/admin/reports/${s1.id}`, {
      method: "PATCH",
      cookie,
      body: { status: "resolved", adminNote: "필터 수정 완료" },
    }),
    env,
    params: { id: s1.id },
  });
  assert.equal(patchRes.status, 200);
  const patched = await patchRes.json();
  assert.equal(patched.report.status, "resolved");
  assert.equal(patched.report.adminNote, "필터 수정 완료");

  // 8. Filter by status=resolved
  const filteredRes = await getReports({
    request: makeReq("/api/admin/reports?status=resolved", { cookie }),
    env,
  });
  const filtered = await filteredRes.json();
  assert.equal(filtered.reports.length, 1);
  assert.equal(filtered.reports[0].id, s1.id);
  assert.deepEqual(filtered.counts, { total: 2, open: 1, reviewing: 0, resolved: 1 });

  // 9. Delete second report
  const delRes = await deleteReport({
    request: makeReq(`/api/admin/reports/${s2.id}`, { method: "DELETE", cookie }),
    env,
    params: { id: s2.id },
  });
  assert.equal(delRes.status, 200);

  const afterDel = await (await getReports({ request: makeReq("/api/admin/reports", { cookie }), env })).json();
  assert.equal(afterDel.reports.length, 1);

  // 10. Logout clears cookie
  const logoutRes = await postLogout({ request: makeReq("/api/admin/logout", { method: "POST", cookie }) });
  assert.equal(logoutRes.status, 200);
  assert.match(logoutRes.headers.get("Set-Cookie") || "", /Max-Age=0/i);
});

test("/dev proxy redirects /dev and /dev/admin, forwards assets and APIs, rewrites Location, and prevents loops", async () => {
  const { onRequest: devProxy } = await import("../functions/dev/[[path]].js");

  // 1. /dev -> 302 /dev/
  const r1 = await devProxy({
    request: new Request("https://atletico-highlights.pages.dev/dev?foo=1"),
    env: {},
  });
  assert.equal(r1.status, 302);
  assert.equal(r1.headers.get("Location"), "/dev/?foo=1");

  // 2. /dev/admin -> 302 /dev/admin/
  const r2 = await devProxy({
    request: new Request("https://atletico-highlights.pages.dev/dev/admin"),
    env: {},
  });
  assert.equal(r2.status, 302);
  assert.equal(r2.headers.get("Location"), "/dev/admin/");

  // 3. /dev/api/bug-reports POST forwards method, body, cookie, and preserves Set-Cookie + rewrites Location
  let capturedUrl = null;
  let capturedInit = null;
  const mockFetch = async (u, init) => {
    capturedUrl = u;
    capturedInit = init;
    return new Response(JSON.stringify({ ok: true }), {
      status: 201,
      headers: {
        "Content-Type": "application/json",
        "Set-Cookie": "atleti_admin_session=abc; Path=/; HttpOnly",
        Location: "https://dev.atletico-highlights.pages.dev/admin/",
      },
    });
  };

  const r3 = await devProxy({
    request: new Request("https://atletico-highlights.pages.dev/dev/api/bug-reports?x=1", {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: "a=1" },
      body: JSON.stringify({ message: "hi" }),
    }),
    env: {},
    fetchImpl: mockFetch,
  });
  assert.equal(capturedUrl, "https://dev.atletico-highlights.pages.dev/api/bug-reports?x=1");
  assert.equal(capturedInit.method, "POST");
  assert.equal(capturedInit.headers.get("X-Dev-Proxy"), "1");
  assert.equal(r3.status, 201);
  assert.equal(r3.headers.get("Location"), "/dev/admin/");
  assert.match(r3.headers.get("Set-Cookie") || "", /atleti_admin_session=abc/);
  assert.equal(r3.headers.get("X-Served-By"), "cf-dev-proxy");

  // 4. Loop guard: direct request on dev preview host falls through to next()
  let nextCalled = false;
  const r4 = await devProxy({
    request: new Request("https://dev.atletico-highlights.pages.dev/dev/"),
    env: {},
    next: () => {
      nextCalled = true;
      return new Response("fallthrough", { status: 404 });
    },
  });
  assert.equal(nextCalled, true);
  assert.equal(r4.status, 404);
});

test("Web Push config, subscribe, dedup sent-check, prune, and unsubscribe lifecycle", async () => {
  const { onRequestGet: getConfig } = await import("../functions/api/push/config.js");
  const { onRequestPost: postSubscribe } = await import("../functions/api/push/subscribe.js");
  const { onRequestPost: postUnsubscribe } = await import("../functions/api/push/unsubscribe.js");
  const { onRequestGet: getSubs } = await import("../functions/api/push/subscriptions.js");
  const { onRequestPost: postPrune } = await import("../functions/api/push/prune.js");
  const { onRequestGet: getSent, onRequestPost: postSent } = await import("../functions/api/push/sent.js");

  const env = {
    PUSH_SUBSCRIPTIONS: createMockKV(),
    VAPID_PUBLIC_KEY: "BTestPublicKeyExample1234567890",
    PUSH_DISPATCH_SECRET: "dispatch-secret-xyz",
  };
  const authHeaders = { Authorization: "Bearer dispatch-secret-xyz" };

  // 1. Config exposes public key
  const cfg = await (await getConfig({ env })).json();
  assert.equal(cfg.configured, true);
  assert.equal(cfg.publicKey, "BTestPublicKeyExample1234567890");

  // 2. Subscriptions endpoint rejects unauthenticated calls
  const unauth = await getSubs({ request: new Request("https://atletico-highlights.pages.dev/api/push/subscriptions"), env });
  assert.equal(unauth.status, 401);

  // 3. Subscribe prod + dev devices
  const sub1 = await postSubscribe({
    request: makeReq("/api/push/subscribe", {
      method: "POST",
      body: {
        env: "prod",
        subscription: { endpoint: "https://fcm.googleapis.com/fcm/send/dev1", keys: { p256dh: "p1", auth: "a1" } },
      },
    }),
    env,
  });
  assert.equal(sub1.status, 201);

  const sub2 = await postSubscribe({
    request: makeReq("/api/push/subscribe", {
      method: "POST",
      body: {
        env: "dev",
        subscription: { endpoint: "https://fcm.googleapis.com/fcm/send/dev2", keys: { p256dh: "p2", auth: "a2" } },
      },
    }),
    env,
  });
  assert.equal(sub2.status, 201);

  // 4. Filter subscriptions by env with Bearer auth
  const prodList = await (
    await getSubs({
      request: new Request("https://atletico-highlights.pages.dev/api/push/subscriptions?env=prod", { headers: authHeaders }),
      env,
    })
  ).json();
  assert.equal(prodList.subscriptions.length, 1);
  assert.equal(prodList.subscriptions[0].endpoint, "https://fcm.googleapis.com/fcm/send/dev1");

  // 5. Per-match dedup check -> mark -> check
  const sCheck1 = await (
    await getSent({
      request: new Request("https://atletico-highlights.pages.dev/api/push/sent?env=prod&key=espn:401915366", { headers: authHeaders }),
      env,
    })
  ).json();
  assert.equal(sCheck1.alreadySent, false);

  const sMark = await postSent({
    request: new Request("https://atletico-highlights.pages.dev/api/push/sent", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ env: "prod", matchKey: "espn:401915366", title: "PSV vs AT 마드리드" }),
    }),
    env,
  });
  assert.equal(sMark.status, 201);

  const sCheck2 = await (
    await getSent({
      request: new Request("https://atletico-highlights.pages.dev/api/push/sent?env=prod&key=espn:401915366", { headers: authHeaders }),
      env,
    })
  ).json();
  assert.equal(sCheck2.alreadySent, true);

  // 6. Prune & unsubscribe
  const pruneRes = await (
    await postPrune({
      request: new Request("https://atletico-highlights.pages.dev/api/push/prune", {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ endpoints: ["https://fcm.googleapis.com/fcm/send/dev1"] }),
      }),
      env,
    })
  ).json();
  assert.equal(pruneRes.pruned, 1);

  const unsubRes = await postUnsubscribe({
    request: makeReq("/api/push/unsubscribe", {
      method: "POST",
      body: { endpoint: "https://fcm.googleapis.com/fcm/send/dev2" },
    }),
    env,
  });
  assert.equal(unsubRes.status, 200);

  const emptyList = await (
    await getSubs({
      request: new Request("https://atletico-highlights.pages.dev/api/push/subscriptions", { headers: authHeaders }),
      env,
    })
  ).json();
  assert.equal(emptyList.subscriptions.length, 0);
});


