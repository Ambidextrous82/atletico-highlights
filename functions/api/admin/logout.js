import { buildLogoutCookie, jsonResponse } from "../_auth.js";

export async function onRequestPost({ request }) {
  return jsonResponse(
    { ok: true },
    200,
    { "Set-Cookie": buildLogoutCookie(request) }
  );
}
