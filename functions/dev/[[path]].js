/**
 * Cloudflare Pages Function proxy: serves the `dev` preview deployment under `/dev/*`
 * on the production domain (e.g., https://atletico-highlights.pages.dev/dev/).
 *
 * - Redirects `/dev` -> `/dev/` and `/dev/admin` -> `/dev/admin/` so relative assets resolve properly.
 * - Rewrites upstream redirects back under `/dev/*`.
 * - Guards against proxy loops when hit directly on `dev.atletico-highlights.pages.dev`.
 */

const DEFAULT_DEV_ORIGIN = "https://dev.atletico-highlights.pages.dev";

function getDevOrigin(env) {
  const configured = String(env?.DEV_PREVIEW_ORIGIN || DEFAULT_DEV_ORIGIN).trim().replace(/\/+$/, "");
  return configured || DEFAULT_DEV_ORIGIN;
}

function rewriteLocation(location, devOrigin) {
  if (!location) return null;
  if (location.startsWith(devOrigin)) {
    const rest = location.slice(devOrigin.length) || "/";
    return rest.startsWith("/dev/") || rest === "/dev" ? rest : `/dev${rest.startsWith("/") ? rest : `/${rest}`}`;
  }
  if (location.startsWith("/") && !location.startsWith("//")) {
    return location.startsWith("/dev/") || location === "/dev" ? location : `/dev${location}`;
  }
  return location;
}

export async function onRequest(context) {
  const { request, env, next } = context;
  const fetchImpl = context.fetchImpl || fetch;
  const url = new URL(request.url);
  const devOrigin = getDevOrigin(env);
  const devHost = new URL(devOrigin).hostname;

  // Prevent infinite loop if accessed on the dev preview host itself
  if (url.hostname === devHost || request.headers.get("X-Dev-Proxy") === "1") {
    return typeof next === "function"
      ? next()
      : new Response("Not Found", { status: 404 });
  }

  // Ensure trailing slash on /dev and /dev/admin so relative paths resolve under /dev/
  if (url.pathname === "/dev" || url.pathname === "/dev/admin") {
    return new Response(null, {
      status: 302,
      headers: {
        Location: `${url.pathname}/${url.search}`,
        "Cache-Control": "no-store",
      },
    });
  }

  const strippedPath = url.pathname.replace(/^\/dev(?=\/|$)/, "") || "/";
  const upstreamUrl = `${devOrigin}${strippedPath}${url.search}`;

  const upstreamHeaders = new Headers(request.headers);
  upstreamHeaders.delete("host");
  upstreamHeaders.set("X-Dev-Proxy", "1");

  const init = {
    method: request.method,
    headers: upstreamHeaders,
    redirect: "manual",
  };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body;
  }

  const upstream = await fetchImpl(upstreamUrl, init);
  const respHeaders = new Headers(upstream.headers);

  const loc = respHeaders.get("Location");
  if (loc) {
    respHeaders.set("Location", rewriteLocation(loc, devOrigin));
  }
  respHeaders.set("X-Served-By", "cf-dev-proxy");

  const contentType = respHeaders.get("Content-Type") || "";
  if (
    contentType.includes("text/html") ||
    contentType.includes("application/json") ||
    strippedPath.startsWith("/api/") ||
    strippedPath === "/sw.js"
  ) {
    respHeaders.set("Cache-Control", "no-store");
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: respHeaders,
  });
}
