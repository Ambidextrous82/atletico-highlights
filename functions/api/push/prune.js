import { jsonResponse } from "../_auth.js";
import { isDispatchAuthorized, isPushStoreConfigured, pruneSubscriptions } from "./_store.js";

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

  const result = await pruneSubscriptions(env, body?.endpoints || []);
  return jsonResponse({ ok: true, pruned: result.pruned }, 200);
}
