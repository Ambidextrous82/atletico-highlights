/**
 * Server-side admin authentication helpers for Cloudflare Pages Functions.
 *
 * Uses Web Crypto API (HMAC-SHA256) with constant-time comparisons and
 * HttpOnly, SameSite=Strict session cookies.
 */

export const SESSION_COOKIE = "atleti_admin_session";
export const SESSION_TTL_SECONDS = 60 * 60 * 24; // 24 hours

const encoder = new TextEncoder();

export function jsonResponse(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      ...extraHeaders,
    },
  });
}

function toBase64Url(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 1) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function fromBase64Url(str) {
  const padded = str.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((str.length + 3) % 4);
  const bin = atob(padded);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes;
}

function timingSafeEqualBytes(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) {
    diff |= a[i] ^ b[i];
  }
  return diff === 0;
}

async function sha256Bytes(text) {
  const digest = await crypto.subtle.digest("SHA-256", encoder.encode(text));
  return new Uint8Array(digest);
}

async function getSigningKey(env) {
  const secret = String(env?.ADMIN_SESSION_SECRET || env?.ADMIN_PASSWORD || "").trim();
  if (!secret) return null;
  const keyMaterial = await sha256Bytes(`atleti-admin-v1:${secret}`);
  return crypto.subtle.importKey(
    "raw",
    keyMaterial,
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"]
  );
}

export function isAuthConfigured(env) {
  return Boolean(String(env?.ADMIN_PASSWORD || "").trim());
}

export async function verifyPassword(input, env) {
  const expected = String(env?.ADMIN_PASSWORD || "").trim();
  if (!expected) return false;
  const candidate = String(input || "");
  const [a, b] = await Promise.all([sha256Bytes(candidate), sha256Bytes(expected)]);
  return timingSafeEqualBytes(a, b);
}

export async function createSessionToken(env, nowMs = Date.now()) {
  const key = await getSigningKey(env);
  if (!key) throw new Error("ADMIN_PASSWORD is not configured");
  const payload = {
    role: "admin",
    iat: Math.floor(nowMs / 1000),
    exp: Math.floor(nowMs / 1000) + SESSION_TTL_SECONDS,
  };
  const payloadB64 = toBase64Url(encoder.encode(JSON.stringify(payload)));
  const sig = new Uint8Array(
    await crypto.subtle.sign("HMAC", key, encoder.encode(payloadB64))
  );
  return `${payloadB64}.${toBase64Url(sig)}`;
}

export async function verifySessionToken(token, env, nowMs = Date.now()) {
  if (!token || typeof token !== "string") return false;
  const parts = token.split(".");
  if (parts.length !== 2) return false;
  const [payloadB64, sigB64] = parts;
  if (!payloadB64 || !sigB64) return false;

  const key = await getSigningKey(env);
  if (!key) return false;

  try {
    const expectedSig = new Uint8Array(
      await crypto.subtle.sign("HMAC", key, encoder.encode(payloadB64))
    );
    const providedSig = fromBase64Url(sigB64);
    if (!timingSafeEqualBytes(expectedSig, providedSig)) return false;

    const payloadJson = new TextDecoder().decode(fromBase64Url(payloadB64));
    const payload = JSON.parse(payloadJson);
    const nowSec = Math.floor(nowMs / 1000);
    return payload?.role === "admin" && typeof payload.exp === "number" && payload.exp > nowSec;
  } catch {
    return false;
  }
}

export function getCookie(request, name) {
  const header = request.headers.get("Cookie") || "";
  const pairs = header.split(";");
  for (const pair of pairs) {
    const idx = pair.indexOf("=");
    if (idx === -1) continue;
    const k = pair.slice(0, idx).trim();
    if (k === name) {
      return decodeURIComponent(pair.slice(idx + 1).trim());
    }
  }
  return null;
}

export async function isAuthenticatedRequest(request, env, nowMs = Date.now()) {
  const token = getCookie(request, SESSION_COOKIE);
  if (!token) return false;
  return verifySessionToken(token, env, nowMs);
}

export function buildSessionCookie(token, request, maxAge = SESSION_TTL_SECONDS) {
  const isHttps = new URL(request.url).protocol === "https:";
  const attrs = [
    `${SESSION_COOKIE}=${encodeURIComponent(token)}`,
    "Path=/",
    "HttpOnly",
    "SameSite=Strict",
    `Max-Age=${maxAge}`,
  ];
  if (isHttps) attrs.push("Secure");
  return attrs.join("; ");
}

export function buildLogoutCookie(request) {
  return buildSessionCookie("", request, 0);
}
