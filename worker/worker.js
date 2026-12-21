/* tsm relay worker — Cloudflare Worker (module syntax).
 *
 * Purpose: browsers cannot fetch www.mnd.gov.tw / moda.gov.tw directly
 * (no CORS headers). This worker is a NARROW allowlisted relay: it forwards
 * only the two official Taiwanese pages the PWA needs and adds CORS headers.
 * Nothing else is proxied; there is no storage, no key, no logging beyond
 * Cloudflare's standard metrics.
 *
 * Static assets (the PWA itself) are served by the ASSETS binding, so the
 * same deployment is both the app host and its own relay:
 *     wrangler deploy
 * Then open https://<worker>.<account>.workers.dev/ and install the PWA.
 *
 * Deploy with your own account: cd worker && wrangler deploy
 */

const ALLOWED_HOST_SUFFIXES = [
  "www.mnd.gov.tw",
  "www.moda.gov.tw",
  "moda.gov.tw",
  // public data APIs without permissive CORS — relayed so the browser can
  // reach them; still read-only official/public sources, no keys involved
  "opensky-network.org",
  "gamma-api.polymarket.com",
];

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, OPTIONS",
  "Access-Control-Max-Age": "86400",
};

const UA =
  "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) " +
  "Chrome/120.0 Safari/537.36 tsm-relay/1.0";

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...CORS },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }

    if (url.pathname === "/api/health") {
      return json({ ok: true, relay: true });
    }

    if (url.pathname === "/relay") {
      if (request.method !== "GET") return json({ error: "GET only" }, 405);
      const target = url.searchParams.get("u");
      if (!target) return json({ error: "missing ?u=" }, 400);
      let parsed;
      try {
        parsed = new URL(target);
      } catch {
        return json({ error: "bad url" }, 400);
      }
      if (parsed.protocol !== "https:") return json({ error: "https only" }, 400);
      if (!ALLOWED_HOST_SUFFIXES.some((h) => parsed.hostname === h)) {
        return json({ error: "host not allowed" }, 403);
      }
      try {
        const upstream = await fetch(parsed.toString(), {
          headers: { "User-Agent": UA, "Accept": "text/html" },
          cf: { cacheTtl: 300 },            // 5 min edge cache is fine for daily pages
        });
        const body = await upstream.arrayBuffer();
        return new Response(body, {
          status: upstream.status,
          headers: {
            "Content-Type": upstream.headers.get("Content-Type") ||
              "text/html; charset=utf-8",
            "X-Tsm-Relay": "mnd-moda-only",
            ...CORS,
          },
        });
      } catch (e) {
        return json({ error: "upstream fetch failed: " + String(e) }, 502);
      }
    }

    // everything else: static PWA assets (index.html, tsm_core.js, ...)
    if (env && env.ASSETS) {
      return env.ASSETS.fetch(request);
    }
    return json({ error: "not found" }, 404);
  },
};
