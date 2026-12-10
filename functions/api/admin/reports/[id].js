import { isAuthenticatedRequest, jsonResponse } from "../../_auth.js";
import { deleteReport, isStoreConfigured, updateReport } from "../../_store.js";

export async function onRequestPatch({ request, env, params }) {
  if (!(await isAuthenticatedRequest(request, env))) {
    return jsonResponse({ error: "UNAUTHORIZED", message: "로그인이 필요합니다." }, 401);
  }
  if (!isStoreConfigured(env)) {
    return jsonResponse(
      { error: "KV_NOT_BOUND", message: "BUG_REPORTS KV 네임스페이스가 연결되지 않았습니다." },
      503
    );
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return jsonResponse({ error: "INVALID_JSON", message: "요청 형식이 올바르지 않습니다." }, 400);
  }

  const result = await updateReport(env, params?.id, body);
  if (result.error) {
    return jsonResponse({ error: "UPDATE_FAILED", message: result.error }, result.status || 400);
  }
  return jsonResponse({ ok: true, report: result.report }, 200);
}

export async function onRequestDelete({ request, env, params }) {
  if (!(await isAuthenticatedRequest(request, env))) {
    return jsonResponse({ error: "UNAUTHORIZED", message: "로그인이 필요합니다." }, 401);
  }
  if (!isStoreConfigured(env)) {
    return jsonResponse(
      { error: "KV_NOT_BOUND", message: "BUG_REPORTS KV 네임스페이스가 연결되지 않았습니다." },
      503
    );
  }

  const result = await deleteReport(env, params?.id);
  if (result.error) {
    return jsonResponse({ error: "DELETE_FAILED", message: result.error }, result.status || 404);
  }
  return jsonResponse({ ok: true, id: result.id }, 200);
}
