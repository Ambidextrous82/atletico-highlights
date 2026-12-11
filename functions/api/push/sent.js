import { jsonResponse } from "../_auth.js";
import {
  hasMatchBeenNotified,
  isDispatchAuthorized,
  isPushStoreConfigured,
  markMatchNotified,
} from "./_store.js";

export async function onRequestGet({ request, env }) {
  if (!(await isDispatchAuthorized(request, env))) {
    return jsonResponse({ error: "UNAUTHORIZED", message: "권한이 없습니다." }, 401);
  }
  if (!isPushStoreConfigured(env)) {
    return jsonResponse(
      { error: "PUSH_STORE_NOT_BOUND", message: "PUSH_SUBSCRIPTIONS KV가 설정되지 않았습니다." },
      503
    );
  }

  const url = new URL(request.url);
  const envName = url.searchParams.get("env") || "prod";
  const matchKey = url.searchParams.get("key") || "";
  const alreadySent = await hasMatchBeenNotified(env, envName, matchKey);
  return jsonResponse({ alreadySent }, 200);
}

export async function onRequestPost({ request, env }) {
  if (!(await isDispatchAuthorized(request, env))) {
    return jsonResponse({ error: "UNAUTHORIZED", message: "권한이 없습니다." }, 401);
  }
  if (!isPushStoreConfigured(env)) {
    return jsonResponse(
      { error: "PUSH_STORE_NOT_BOUND", message: "PUSH_SUBSCRIPTIONS KV가 설정되지 않았습니다." },
      503
    );
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return jsonResponse({ error: "INVALID_JSON", message: "요청 형식이 올바르지 않습니다." }, 400);
  }

  const result = await markMatchNotified(env, body?.env || "prod", body?.matchKey, {
    title: body?.title || "",
  });
  if (result.error) {
    return jsonResponse({ error: "VALIDATION_ERROR", message: result.error }, result.status || 400);
  }
  return jsonResponse({ ok: true, sent: result.sent }, 201);
}
