import {
  buildSessionCookie,
  createSessionToken,
  isAuthConfigured,
  jsonResponse,
  verifyPassword,
} from "../_auth.js";

export async function onRequestPost({ request, env }) {
  if (!isAuthConfigured(env)) {
    return jsonResponse(
      {
        error: "ADMIN_NOT_CONFIGURED",
        message: "Cloudflare Pages 환경변수 ADMIN_PASSWORD가 설정되지 않았습니다.",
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

  const ok = await verifyPassword(body?.password, env);
  if (!ok) {
    return jsonResponse({ error: "INVALID_CREDENTIALS", message: "비밀번호가 올바르지 않습니다." }, 401);
  }

  const token = await createSessionToken(env);
  return jsonResponse(
    { ok: true },
    200,
    { "Set-Cookie": buildSessionCookie(token, request) }
  );
}
