import { isAuthenticatedRequest, jsonResponse } from "../_auth.js";
import { isStoreConfigured, listReports } from "../_store.js";

export async function onRequestGet({ request, env }) {
  if (!(await isAuthenticatedRequest(request, env))) {
    return jsonResponse({ error: "UNAUTHORIZED", message: "로그인이 필요합니다." }, 401);
  }
  if (!isStoreConfigured(env)) {
    return jsonResponse(
      {
        error: "KV_NOT_BOUND",
        message: "BUG_REPORTS KV 네임스페이스가 연결되지 않았습니다.",
      },
      503
    );
  }

  const url = new URL(request.url);
  const status = url.searchParams.get("status") || "";
  const limit = url.searchParams.get("limit") || "200";
  const result = await listReports(env, { status, limit });
  return jsonResponse(result, 200);
}
