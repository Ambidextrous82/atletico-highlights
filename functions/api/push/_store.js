/**
 * Cloudflare KV helpers and Bearer auth for Web Push subscriptions (env.PUSH_SUBSCRIPTIONS).
 */

const SUB_PREFIX = "sub:";
const SENT_PREFIX = "sent:";
const SENT_TTL_SECONDS = 60 * 60 * 24 * 30; // 30 days
const encoder = new TextEncoder();

export function isPushStoreConfigured(env) {
  return Boolean(
    env?.PUSH_SUBSCRIPTIONS &&
      typeof env.PUSH_SUBSCRIPTIONS.get === "function" &&
      typeof env.PUSH_SUBSCRIPTIONS.put === "function" &&
      typeof env.PUSH_SUBSCRIPTIONS.delete === "function" &&
      typeof env.PUSH_SUBSCRIPTIONS.list === "function"
  );
}

async function sha256Hex(text) {
  const digest = await crypto.subtle.digest("SHA-256", encoder.encode(String(text || "")));
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function timingSafeEqualHex(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

export async function isDispatchAuthorized(request, env) {
  const expected = String(env?.PUSH_DISPATCH_SECRET || "").trim();
  if (!expected) return false;
  const auth = request.headers.get("Authorization") || "";
  if (!auth.startsWith("Bearer ")) return false;
  const candidate = auth.slice(7).trim();
  if (!candidate) return false;
  const [a, b] = await Promise.all([sha256Hex(candidate), sha256Hex(expected)]);
  return timingSafeEqualHex(a, b);
}

export function normalizeEnvName(val) {
  return String(val || "").trim().toLowerCase() === "dev" ? "dev" : "prod";
}

function validateEndpoint(endpoint) {
  try {
    const u = new URL(String(endpoint || ""));
    return u.protocol === "https:" ? u.toString() : null;
  } catch {
    return null;
  }
}

export async function subscriptionKeyForEndpoint(endpoint) {
  const hash = await sha256Hex(endpoint);
  return `${SUB_PREFIX}${hash.slice(0, 32)}`;
}

export async function saveSubscription(env, input = {}, nowMs = Date.now()) {
  const endpoint = validateEndpoint(input.endpoint);
  const p256dh = String(input?.keys?.p256dh || "").trim();
  const auth = String(input?.keys?.auth || "").trim();
  if (!endpoint || !p256dh || !auth) {
    return { error: "유효한 푸시 구독 정보가 아닙니다.", status: 400 };
  }

  const key = await subscriptionKeyForEndpoint(endpoint);
  const existing = await env.PUSH_SUBSCRIPTIONS.get(key, { type: "json" });
  const nowIso = new Date(nowMs).toISOString();
  const envName = normalizeEnvName(input.env);
  const record = {
    id: key.slice(SUB_PREFIX.length),
    endpoint,
    keys: { p256dh, auth },
    env: envName,
    userAgent: String(input.userAgent || "").trim().slice(0, 300),
    createdAt: existing?.createdAt || nowIso,
    updatedAt: nowIso,
  };

  await env.PUSH_SUBSCRIPTIONS.put(key, JSON.stringify(record), {
    metadata: { env: envName, updatedAt: nowIso },
  });
  return { subscription: record };
}

export async function deleteSubscription(env, endpoint) {
  const valid = validateEndpoint(endpoint);
  if (!valid) return { error: "유효한 endpoint가 아닙니다.", status: 400 };
  const key = await subscriptionKeyForEndpoint(valid);
  await env.PUSH_SUBSCRIPTIONS.delete(key);
  return { deleted: true, id: key.slice(SUB_PREFIX.length) };
}

export async function listSubscriptions(env, { envFilter = "", limit = 500 } = {}) {
  const safeLimit = Math.min(Math.max(1, Number(limit) || 500), 1000);
  const listed = await env.PUSH_SUBSCRIPTIONS.list({ prefix: SUB_PREFIX, limit: safeLimit });
  const items = await Promise.all(
    (listed.keys || []).map((k) => env.PUSH_SUBSCRIPTIONS.get(k.name, { type: "json" }))
  );
  let subs = items.filter(Boolean);
  if (envFilter === "prod" || envFilter === "dev") {
    subs = subs.filter((s) => normalizeEnvName(s.env) === envFilter);
  }
  return { subscriptions: subs, total: subs.length };
}

export async function pruneSubscriptions(env, endpoints = []) {
  const list = Array.isArray(endpoints) ? endpoints : [];
  let pruned = 0;
  for (const ep of list) {
    const valid = validateEndpoint(ep);
    if (!valid) continue;
    const key = await subscriptionKeyForEndpoint(valid);
    await env.PUSH_SUBSCRIPTIONS.delete(key);
    pruned += 1;
  }
  return { pruned };
}

function cleanMatchKey(key) {
  return String(key || "")
    .trim()
    .replace(/[^a-zA-Z0-9:_-]/g, "")
    .slice(0, 120);
}

export async function hasMatchBeenNotified(env, envName, matchKey) {
  const cleanKey = cleanMatchKey(matchKey);
  if (!cleanKey) return false;
  const fullKey = `${SENT_PREFIX}${normalizeEnvName(envName)}:${cleanKey}`;
  const existing = await env.PUSH_SUBSCRIPTIONS.get(fullKey, { type: "json" });
  return Boolean(existing);
}

export async function markMatchNotified(env, envName, matchKey, meta = {}, nowMs = Date.now()) {
  const cleanKey = cleanMatchKey(matchKey);
  if (!cleanKey) return { error: "유효한 matchKey가 필요합니다.", status: 400 };
  const normEnv = normalizeEnvName(envName);
  const fullKey = `${SENT_PREFIX}${normEnv}:${cleanKey}`;
  const record = {
    env: normEnv,
    matchKey: cleanKey,
    title: String(meta.title || "").trim().slice(0, 200),
    notifiedAt: new Date(nowMs).toISOString(),
  };
  await env.PUSH_SUBSCRIPTIONS.put(fullKey, JSON.stringify(record), {
    expirationTtl: SENT_TTL_SECONDS,
  });
  return { sent: record };
}
