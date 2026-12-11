import { jsonResponse } from "../_auth.js";
import { isPushStoreConfigured, saveSubscription } from "./_store.js";

export async function onRequestPost({ request, env }) {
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

  const sub = body?.subscription || body || {};
  const result = await saveSubscription(env, {
    endpoint: sub.endpoint,
    keys: sub.keys,
    env: body?.env,
    userAgent: request.headers.get("User-Agent") || body?.userAgent || "",
  });

  if (result.error) {
    return jsonResponse({ error: "VALIDATION_ERROR", message: result.error }, result.status || 400);
  }
  return jsonResponse({ ok: true, id: result.subscription.id, env: result.subscription.env }, 201);
}
