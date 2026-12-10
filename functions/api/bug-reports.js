import { jsonResponse } from "./_auth.js";
import { createReport, isStoreConfigured } from "./_store.js";

export async function onRequestPost({ request, env }) {
  if (!isStoreConfigured(env)) {
    return jsonResponse(
      {
        error: "KV_NOT_BOUND",
        message: "버그 리포트 저장소(BUG_REPORTS KV)가 아직 연결되지 않았습니다.",
      },
      503
    );
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return jsonResponse({ error: "INVALID_JSON", message: "요청 형식이 올바르지 않습니다." }, 400);
  }

  const enriched = {
    ...body,
    userAgent: body?.userAgent || request.headers.get("User-Agent") || "",
    pageUrl: body?.pageUrl || request.headers.get("Referer") || "",
  };

  const result = await createReport(env, enriched);
  if (result.error) {
    return jsonResponse({ error: "VALIDATION_ERROR", message: result.error }, result.status || 400);
  }

  return jsonResponse(
    {
      ok: true,
      id: result.report.id,
      createdAt: result.report.createdAt,
    },
    201
  );
}
