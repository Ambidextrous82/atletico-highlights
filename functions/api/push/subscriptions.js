import { isAuthenticatedRequest, jsonResponse } from "../_auth.js";
import { isDispatchAuthorized, isPushStoreConfigured, listSubscriptions } from "./_store.js";

export async function onRequestGet({ request, env }) {
  const authorized =
    (await isDispatchAuthorized(request, env)) || (await isAuthenticatedRequest(request, env));
  if (!authorized) {
    return jsonResponse({ error: "UNAUTHORIZED", message: "권한이 없습니다." }, 401);
  }
  if (!isPushStoreConfigured(env)) {
    return jsonResponse(
      { error: "PUSH_STORE_NOT_BOUND", message: "PUSH_SUBSCRIPTIONS KV가 설정되지 않았습니다." },
      503
    );
  }

  const url = new URL(request.url);
  const envFilter = (url.searchParams.get("env") || "").trim().toLowerCase();
  const limit = url.searchParams.get("limit") || "500";
  const result = await listSubscriptions(env, { envFilter, limit });
  return jsonResponse(result, 200);
}
