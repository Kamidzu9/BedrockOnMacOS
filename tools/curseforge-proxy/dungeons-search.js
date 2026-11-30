// Minecraft Dungeons search for Blockintosh's CurseForge proxy (cf-proxy.djkiid-mason.workers.dev).
//
// The proxy's project/<id>, project/<id>/description, project/<id>/files and download-url routes already pass any
// game's projects through; Blockintosh checks the game ID itself (scripts/launcher_dungeons_mods.py). Only search is
// pinned to Bedrock (gameId 78022). This adds GET /dungeons/search for Minecraft Dungeons (gameId 69271), with the
// same response shape as /search plus the gameId it searched, which Blockintosh requires before it shows a result.
//
// cf-proxy was made in the Cloudflare dashboard, so it is one script edited there (Workers & Pages → cf-proxy →
// Edit code). Paste everything below this comment at the end of that script, then add one route at the top of its
// fetch handler, before the existing routes. Pass the CurseForge key the worker already reads; the key stays in the
// worker. Its name is under the worker's Settings → Variables and Secrets.
//
//   Module syntax (export default { async fetch(request, env, ctx) { … } }):
//     const url = new URL(request.url);
//     if (request.method === 'GET' && url.pathname === '/dungeons/search') {
//       return dungeonsSearch(url, env.CF_API_KEY, ctx);   // the key's binding name
//     }
//
//   Service-worker syntax (addEventListener('fetch', event => …)): secrets are globals, and there is no ctx
//     const url = new URL(event.request.url);
//     if (event.request.method === 'GET' && url.pathname === '/dungeons/search') {
//       return event.respondWith(dungeonsSearch(url, CF_API_KEY, event));   // the key's binding name
//     }
//
// Then Deploy, and check: https://cf-proxy.djkiid-mason.workers.dev/dungeons/search?pageSize=2 shows "gameId":69271.

const DUNGEONS_CF_API = 'https://api.curseforge.com/v1';
const DUNGEONS_GAME_ID = 69271;
// CurseForge's ModsSearchSortField: Featured, Popularity, LastUpdated, TotalDownloads, ReleasedDate
const DUNGEONS_SORTS = new Set([1, 2, 3, 6, 11]);
let dungeonsModsClassId = null;   // the Mods class (slug "mods"); the Utility class holds the mod kit, not mods

async function dungeonsCurseForge(path, apiKey) {
  const response = await fetch(DUNGEONS_CF_API + path, { headers: { 'x-api-key': apiKey, Accept: 'application/json' } });
  if (!response.ok) throw new Response('CurseForge ' + response.status, { status: response.status === 429 ? 429 : 502 });
  return response.json();
}

async function dungeonsModsClassFor(apiKey) {
  if (dungeonsModsClassId) return dungeonsModsClassId;
  const { data } = await dungeonsCurseForge('/categories?gameId=' + DUNGEONS_GAME_ID + '&classesOnly=true', apiKey);
  const found = (data || []).find((item) => item.isClass && item.slug === 'mods');
  if (!found) throw new Response('No Mods class for Minecraft Dungeons', { status: 502 });
  dungeonsModsClassId = found.id;
  return dungeonsModsClassId;
}

async function dungeonsSearch(url, apiKey, ctx) {   // ctx: the fetch context or event, for waitUntil
  try {
    const cache = caches.default;
    const cacheKey = new Request(url.toString(), { method: 'GET' });
    const cached = await cache.match(cacheKey);
    if (cached) return cached;

    const query = (url.searchParams.get('q') || '').slice(0, 200);
    const sortField = Number(url.searchParams.get('sortField') || 2);
    const sortOrder = url.searchParams.get('sortOrder') === 'asc' ? 'asc' : 'desc';
    const page = Math.max(0, Math.min(500, Number(url.searchParams.get('page') || 0) | 0));
    const pageSize = Math.max(1, Math.min(50, Number(url.searchParams.get('pageSize') || 20) | 0));
    if (!DUNGEONS_SORTS.has(sortField)) return new Response('Invalid sort', { status: 400 });
    // CurseForge allows index + pageSize up to 10,000
    if (page * pageSize + pageSize > 10000) return new Response('Page out of range', { status: 400 });

    const classId = await dungeonsModsClassFor(apiKey);
    const search = new URLSearchParams({ gameId: String(DUNGEONS_GAME_ID), classId: String(classId), sortField: String(sortField),
                                         sortOrder, index: String(page * pageSize), pageSize: String(pageSize) });
    if (query) search.set('searchFilter', query);
    const { data, pagination } = await dungeonsCurseForge('/mods/search?' + search, apiKey);
    const body = {
      gameId: DUNGEONS_GAME_ID, page, pageSize, total: Math.min(pagination?.totalCount || 0, 10000),
      results: (data || []).filter((mod) => mod.gameId === DUNGEONS_GAME_ID).map((mod) => ({
        id: mod.id, name: mod.name, slug: mod.slug, author: mod.authors?.[0]?.name || '', summary: mod.summary || '',
        thumbnailUrl: mod.logo?.thumbnailUrl || null, downloads: mod.downloadCount || 0, dateModified: mod.dateModified,
      })),
    };
    const response = new Response(JSON.stringify(body), {
      headers: { 'Content-Type': 'application/json', 'Cache-Control': 'public, max-age=300' },
    });
    if (ctx) ctx.waitUntil(cache.put(cacheKey, response.clone()));
    return response;
  } catch (error) {
    if (error instanceof Response) return error;
    return new Response('Proxy error', { status: 502 });
  }
}
