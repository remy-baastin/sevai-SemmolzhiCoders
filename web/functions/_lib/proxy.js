// Forwards a request to the Sev-ai API (BACKEND_URL), keeping path and query.
// Frontend and API then share one origin: no CORS, and the on-device document
// reader (served by the API at /extractor/) shares this site's storage.
export async function proxy({ request, env }) {
  if (!env.BACKEND_URL) {
    return Response.json({ error: 'BACKEND_URL is not configured' }, { status: 503 });
  }
  const url = new URL(request.url);
  const target = env.BACKEND_URL.replace(/\/$/, '') + url.pathname + url.search;
  try {
    return await fetch(target, {
      method: request.method,
      headers: request.headers,
      body: ['GET', 'HEAD'].includes(request.method) ? undefined : await request.arrayBuffer(),
      redirect: 'manual',
    });
  } catch {
    return Response.json({ error: 'API unreachable: it may be waking up, try again in a minute.' }, { status: 502 });
  }
}
