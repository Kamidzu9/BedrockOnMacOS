// cf-proxy (https://cf-proxy.djkiid-mason.workers.dev): the CurseForge proxy made in the Cloudflare dashboard for
// Prism (Bedrock add-ons), which Blockintosh's Add-ons tab also uses. This copy adds GET /dungeons/search for
// Minecraft Dungeons' Mods tab (docs/dungeons.md, Mods); the rest is the deployed worker unchanged. The CurseForge key
// is the worker's CURSEFORGE_API_KEY secret, never in this file. Deploy by replacing the script in the dashboard.
export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname;
    const CF_BASE = "https://api.curseforge.com/v1";

    // --------------------------------
    // BEDROCK ROOT CLASSES (INTROSPECT)
    // --------------------------------
    if (path === "/classes") {
      const targetUrl = `${CF_BASE}/categories?gameId=78022`;
      return proxy(request, env, ctx, targetUrl, 86400);
    }

    // --------------------------------
    // SEARCH / DISCOVER
    // --------------------------------
    if (path === "/search") {
      const q = url.searchParams.get("q") ?? "";
      const page = parseInt(url.searchParams.get("page") ?? "0", 10);
      const pageSize = parseInt(url.searchParams.get("pageSize") ?? "20", 10);
      const type = url.searchParams.get("type") ?? "addons";

      // Sorting: supports either numeric sortField or friendly sort name
      // - sortField: 1..12 (CurseForge ModsSearchSortField)
      // - sortOrder: asc|desc
      // Friendly aliases:
      // - sort: featured|popularity|lastUpdated|name|author|totalDownloads|category|gameVersion|earlyAccess|featuredReleased|releasedDate|rating
      // - order: asc|desc
      const sortField = normalizeSortField(url);
      const sortOrder = normalizeSortOrder(url);

      // ✅ REAL Bedrock root classes
      const ROOT_CLASS_IDS = {
        addons: 4984,
        maps: 6913,
        texturepacks: 6929,
        scripts: 6940,
        skins: 6925,
      };

      const classId = ROOT_CLASS_IDS[type];

      const cfUrl = new URL(`${CF_BASE}/mods/search`);
      cfUrl.searchParams.set("gameId", "78022");
      cfUrl.searchParams.set("pageSize", String(pageSize));
      cfUrl.searchParams.set("index", String(page * pageSize));

      if (q) cfUrl.searchParams.set("searchFilter", q);
      if (classId) cfUrl.searchParams.set("classId", String(classId));

      // ✅ Apply sorting if provided/valid
      // If not provided, CurseForge defaults apply.
      if (sortField != null) cfUrl.searchParams.set("sortField", String(sortField));
      if (sortOrder != null) cfUrl.searchParams.set("sortOrder", sortOrder);

      return proxyAndNormalizeSearch(request, env, ctx, cfUrl.toString(), 300);
    }

    // --------------------------------
    // MINECRAFT DUNGEONS SEARCH (Blockintosh)
    // --------------------------------
    // Same query and response as /search, for Minecraft Dungeons' Mods class. The response names the game it
    // searched (gameId), which Blockintosh checks before showing results. /project/* already serves any game.
    if (path === "/dungeons/search") {
      const q = url.searchParams.get("q") ?? "";
      const page = Math.max(0, parseInt(url.searchParams.get("page") ?? "0", 10) || 0);
      const pageSize = Math.min(50, Math.max(1, parseInt(url.searchParams.get("pageSize") ?? "20", 10) || 20));
      // CurseForge serves at most 10,000 results (index + pageSize)
      if (page * pageSize + pageSize > 10000) return new Response("Page out of range", { status: 400 });

      const classId = await dungeonsModsClassId(env, CF_BASE);
      if (classId == null) return new Response("Minecraft Dungeons classes unavailable", { status: 502 });

      const cfUrl = new URL(`${CF_BASE}/mods/search`);
      cfUrl.searchParams.set("gameId", String(DUNGEONS_GAME_ID));
      cfUrl.searchParams.set("classId", String(classId));
      cfUrl.searchParams.set("pageSize", String(pageSize));
      cfUrl.searchParams.set("index", String(page * pageSize));
      if (q) cfUrl.searchParams.set("searchFilter", q.slice(0, 200));

      const sortField = normalizeSortField(url);
      const sortOrder = normalizeSortOrder(url);
      if (sortField != null) cfUrl.searchParams.set("sortField", String(sortField));
      if (sortOrder != null) cfUrl.searchParams.set("sortOrder", sortOrder);

      return proxyAndNormalizeSearch(request, env, ctx, cfUrl.toString(), 300, { gameId: DUNGEONS_GAME_ID });
    }

    // --------------------------------
    // PROJECT DETAILS
    // --------------------------------
    const projectMatch = path.match(/^\/project\/(\d+)$/);
    if (projectMatch) {
      const projectId = projectMatch[1];
      const targetUrl = `${CF_BASE}/mods/${projectId}`;
      return proxy(request, env, ctx, targetUrl, 86400);
    }

    // --------------------------------
    // PROJECT DESCRIPTION (HTML)
    // --------------------------------
    const descriptionMatch = path.match(/^\/project\/(\d+)\/description$/);
    if (descriptionMatch) {
      const projectId = descriptionMatch[1];

      const cfUrl = new URL(`${CF_BASE}/mods/${projectId}/description`);
      cfUrl.searchParams.set("markup", "true");

      return proxy(request, env, ctx, cfUrl.toString(), 86400);
    }

    // --------------------------------
    // PROJECT FILES
    // --------------------------------
    const filesMatch = path.match(/^\/project\/(\d+)\/files$/);
    if (filesMatch) {
      const projectId = filesMatch[1];
      const page = parseInt(url.searchParams.get("page") ?? "0", 10);
      const pageSize = parseInt(url.searchParams.get("pageSize") ?? "50", 10);

      const targetUrl =
        `${CF_BASE}/mods/${projectId}/files?pageSize=${pageSize}&index=${page * pageSize}`;

      return proxy(request, env, ctx, targetUrl, 900);
    }

    return new Response("Not Found", { status: 404 });
  },
};

// --------------------------------
// MINECRAFT DUNGEONS (Blockintosh)
// --------------------------------
const DUNGEONS_GAME_ID = 69271;
let dungeonsModsClass = null; // CurseForge's "Mods" class for Dungeons (its "Utility" class holds the mod kit)

async function dungeonsModsClassId(env, CF_BASE) {
  if (dungeonsModsClass != null) return dungeonsModsClass;
  const res = await fetch(`${CF_BASE}/categories?gameId=${DUNGEONS_GAME_ID}&classesOnly=true`, {
    headers: {
      "x-api-key": env.CURSEFORGE_API_KEY,
      "Accept": "application/json",
      "User-Agent": "Prism/1.0 (+https://multision.dev)",
    },
  });
  if (!res.ok) return null;
  const raw = await res.json();
  const found = (raw.data ?? []).find((item) => item.isClass && item.slug === "mods");
  dungeonsModsClass = found?.id ?? null;
  return dungeonsModsClass;
}

// --------------------------------
// SORT NORMALIZATION
// --------------------------------
function normalizeSortField(url) {
  // Primary: numeric sortField
  const rawSortField = url.searchParams.get("sortField");
  const rawSort = url.searchParams.get("sort");

  // If numeric provided, validate it
  if (rawSortField != null && rawSortField !== "") {
    const n = parseInt(rawSortField, 10);
    if (Number.isFinite(n) && n >= 1 && n <= 12) return n;
    return null; // invalid -> ignore
  }

  // Optional: friendly string
  if (rawSort != null && rawSort !== "") {
    const key = rawSort.trim().toLowerCase();

    const map = {
      featured: 1,
      popularity: 2,
      lastupdated: 3,
      last_updated: 3,
      updated: 3,
      name: 4,
      author: 5,
      totaldownloads: 6,
      total_downloads: 6,
      downloads: 6,
      category: 7,
      gameversion: 8,
      game_version: 8,
      earlyaccess: 9,
      early_access: 9,
      featuredreleased: 10,
      featured_released: 10,
      releaseddate: 11,
      released_date: 11,
      rating: 12,
    };

    return map[key] ?? null;
  }

  return null;
}

function normalizeSortOrder(url) {
  const rawSortOrder = url.searchParams.get("sortOrder");
  const rawOrder = url.searchParams.get("order");

  const value = (rawSortOrder ?? rawOrder ?? "").trim().toLowerCase();
  if (value === "asc" || value === "desc") return value;
  return null;
}

// --------------------------------
// RAW PROXY (CACHE + SAFE HEADERS)
// --------------------------------
async function proxy(request, env, ctx, targetUrl, ttl) {
  const cache = caches.default;
  const cacheKey = new Request(request.url);
  const cached = await cache.match(cacheKey);
  if (cached) return cached;

  const res = await fetch(targetUrl, {
    headers: {
      "x-api-key": env.CURSEFORGE_API_KEY,
      "Accept": "application/json",
      "User-Agent": "Prism/1.0 (+https://multision.dev)",
    },
  });

  const response = new Response(res.body, {
    status: res.status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": `public, max-age=${ttl}`,
    },
  });

  ctx.waitUntil(cache.put(cacheKey, response.clone()));
  return response;
}

// --------------------------------
// NORMALIZED SEARCH (APP-FRIENDLY)
// --------------------------------
async function proxyAndNormalizeSearch(request, env, ctx, targetUrl, ttl, extra = {}) {
  const baseRes = await proxy(request, env, ctx, targetUrl, ttl);
  if (baseRes.status !== 200) return baseRes;

  const raw = await baseRes.json();
  const reqUrl = new URL(request.url);

  const pageSize = parseInt(reqUrl.searchParams.get("pageSize") ?? "20", 10);
  const page = parseInt(reqUrl.searchParams.get("page") ?? "0", 10);

  const results = (raw.data ?? []).map((mod) => ({
    id: mod.id,
    name: mod.name,
    slug: mod.slug,
    author: mod.authors?.[0]?.name ?? "Unknown",
    summary: mod.summary ?? "",
    thumbnailUrl: mod.logo?.thumbnailUrl ?? null,
    downloads: mod.downloadCount ?? 0,
  }));

  return new Response(
    JSON.stringify({
      ...extra,
      results,
      page,
      pageSize,
      total: raw.pagination?.totalCount ?? results.length,
    }),
    {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": `public, max-age=${ttl}`,
      },
    }
  );
}
