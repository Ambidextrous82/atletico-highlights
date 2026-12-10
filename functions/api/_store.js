/**
 * Cloudflare KV storage helpers for bug reports (binding: env.BUG_REPORTS).
 *
 * Uses reverse-timestamp keys (`report:<revTs>_<id>`) so KV.list() returns
 * reports newest-first with zero single-key write contention.
 */

const KEY_PREFIX = "report:";
const MAX_TS = 9999999999999; // year 2286
export const VALID_STATUSES = new Set(["open", "reviewing", "resolved"]);

export function isStoreConfigured(env) {
  return Boolean(
    env?.BUG_REPORTS &&
      typeof env.BUG_REPORTS.get === "function" &&
      typeof env.BUG_REPORTS.put === "function" &&
      typeof env.BUG_REPORTS.list === "function"
  );
}

function cleanText(val, maxLen) {
  if (val == null) return "";
  return String(val).trim().slice(0, maxLen);
}

function makeKey(createdMs, id) {
  const rev = String(Math.max(0, MAX_TS - createdMs)).padStart(13, "0");
  return `${KEY_PREFIX}${rev}_${id}`;
}

export async function createReport(env, input = {}, nowMs = Date.now()) {
  const message = cleanText(input.message, 2000);
  if (!message) {
    return { error: "내용을 입력해 주세요.", status: 400 };
  }

  const id = crypto.randomUUID();
  const createdAt = new Date(nowMs).toISOString();
  const screenWidth = Number.isFinite(Number(input.screenWidth)) ? Number(input.screenWidth) : null;
  const screenHeight = Number.isFinite(Number(input.screenHeight)) ? Number(input.screenHeight) : null;
  const envName = cleanText(input.env, 16) || "dev";

  const record = {
    id,
    key: makeKey(nowMs, id),
    message,
    contact: cleanText(input.contact, 200) || "미입력",
    env: envName,
    pageUrl: cleanText(input.pageUrl, 500),
    userAgent: cleanText(input.userAgent, 400),
    screen: screenWidth && screenHeight ? `${screenWidth}x${screenHeight}` : "",
    theme: cleanText(input.theme, 16) || "dark",
    status: "open",
    adminNote: "",
    createdAt,
    updatedAt: createdAt,
  };

  await env.BUG_REPORTS.put(record.key, JSON.stringify(record), {
    metadata: { id, status: record.status, env: record.env, createdAt },
  });
  return { report: record };
}

export async function listReports(env, { status = "", limit = 200 } = {}) {
  const safeLimit = Math.min(Math.max(1, Number(limit) || 200), 500);
  const listed = await env.BUG_REPORTS.list({ prefix: KEY_PREFIX, limit: safeLimit });
  const rawItems = await Promise.all(
    (listed.keys || []).map((k) => env.BUG_REPORTS.get(k.name, { type: "json" }))
  );

  let reports = rawItems.filter(Boolean);
  reports.sort((a, b) => String(b.createdAt || "").localeCompare(String(a.createdAt || "")));

  const counts = { total: reports.length, open: 0, reviewing: 0, resolved: 0 };
  for (const r of reports) {
    if (r.status === "reviewing") counts.reviewing += 1;
    else if (r.status === "resolved") counts.resolved += 1;
    else counts.open += 1;
  }

  if (status && VALID_STATUSES.has(status)) {
    reports = reports.filter((r) => (r.status || "open") === status);
  }

  return { reports, counts };
}

async function findKeyById(env, id) {
  if (!id) return null;
  const listed = await env.BUG_REPORTS.list({ prefix: KEY_PREFIX, limit: 1000 });
  const suffix = `_${id}`;
  const match = (listed.keys || []).find(
    (k) => k.name.endsWith(suffix) || k.metadata?.id === id
  );
  return match ? match.name : null;
}

export async function updateReport(env, id, patch = {}, nowMs = Date.now()) {
  const key = await findKeyById(env, id);
  if (!key) return { error: "리포트를 찾을 수 없습니다.", status: 404 };

  const existing = await env.BUG_REPORTS.get(key, { type: "json" });
  if (!existing) return { error: "리포트를 찾을 수 없습니다.", status: 404 };

  if (patch.status !== undefined) {
    if (!VALID_STATUSES.has(patch.status)) {
      return { error: "유효하지 않은 상태 값입니다.", status: 400 };
    }
    existing.status = patch.status;
  }
  if (patch.adminNote !== undefined) {
    existing.adminNote = cleanText(patch.adminNote, 1000);
  }
  existing.updatedAt = new Date(nowMs).toISOString();

  await env.BUG_REPORTS.put(key, JSON.stringify(existing), {
    metadata: {
      id: existing.id,
      status: existing.status,
      env: existing.env,
      createdAt: existing.createdAt,
    },
  });
  return { report: existing };
}

export async function deleteReport(env, id) {
  const key = await findKeyById(env, id);
  if (!key) return { error: "리포트를 찾을 수 없습니다.", status: 404 };
  await env.BUG_REPORTS.delete(key);
  return { deleted: true, id };
}
