import { jsonResponse } from "../_auth.js";
import { isPushStoreConfigured } from "./_store.js";

export async function onRequestGet({ env }) {
  const publicKey = String(env?.VAPID_PUBLIC_KEY || "").trim();
  const configured = Boolean(publicKey && isPushStoreConfigured(env));
  return jsonResponse({ configured, publicKey: configured ? publicKey : "" }, 200);
}
