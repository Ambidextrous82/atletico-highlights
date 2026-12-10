import { isAuthConfigured, isAuthenticatedRequest, jsonResponse } from "../_auth.js";
import { isStoreConfigured } from "../_store.js";

export async function onRequestGet({ request, env }) {
  const authenticated = await isAuthenticatedRequest(request, env);
  return jsonResponse({
    authenticated,
    authConfigured: isAuthConfigured(env),
    kvConfigured: isStoreConfigured(env),
  });
}
