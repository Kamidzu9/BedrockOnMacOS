# Windows 10 Edition (UWP): in-game account bridge — plan

Status, 2026-11-28: steps 1 to 3 are built (patches/uwp 0003 and 0004, `launcher_uwp.play`). The first live test (before
step 3) reached the menu, but Sign In stopped at the game's first web request. Before them, the Windows 10 Edition experiment (see [uwp-feasibility.md](uwp-feasibility.md)) ran without
Xbox sign-in: its token broker answered "no Xbox account signed in" and made nothing up. That is still the answer for
offline profiles and for any failure. This is how the game gets the player's real Xbox account.

## Route: the GDK sign-in Blockintosh already ships

0.7.0 signs the GDK game in as **Minecraft for Windows** itself: from the unified Microsoft sign-in, the launcher
mints a Windows-title session (`launcher_auth.windows_title_tokens`: client `0000000040159362`, title 896928775, a
Win32 device and its proof key) and hands it to the game in the pre-auth file named by `WINEGDK_PREAUTH_DEVICE`.
`WindowsTitleRenewal` renews it every 30 minutes. WineGDK's `xgameruntime.dll` reads that file, signs the player in
(`XUserAddAsync`) and answers every `XUserGetTokenAndSignature` request: an XSTS token for the request's relying
party plus the request signature made with the device's proof key.

Windows 10 Edition asks for the same two things through a different door: `WebAuthenticationCoreManager` token
requests whose properties name the URL, method and headers, and whose responses carry the token, its `Signature` and
the user's claims. So the UWP broker in twinapi.appcore can answer them with the GDK runtime, inside the game process:

1. **Launcher** (`launcher_uwp.play`): for a linked profile, prepare the same Windows-title pre-auth file for the UWP
   prefix as GDK launches do, install `xgameruntime.dll` (and the threading delegate) into that prefix, pass
   `WINEGDK_PREAUTH_DEVICE`, and run `WindowsTitleRenewal` for the session. Offline profiles get none of this and stay
   signed out.
2. **twinapi.appcore** (`auth_probe.c`): when `WINEGDK_PREAUTH_DEVICE` is set, load `xgameruntime.dll`, get
   `IXUserImpl` through `QueryApiImpl`, and sign in silently once (`XUserAddAsync` with AddDefaultUserSilently).
   For each `WebTokenRequest`, call `XUserGetTokenAndSignatureUtf16Async` with the request's URL, method, headers and
   body, and return a `WebTokenResponse` with the real token and signature. Its properties (XboxUserId, Gamertag,
   AgeGroup, Privileges, …) come from the token's claims and `XUserGetId`/`XUserGetGamertag`. `FindAccountAsync` returns
   the signed-in account. Any failure ends signed out, as today: never a made-up answer.
3. **gamingtcui**: `CheckGamingPrivilege` asks `XUserCheckPrivilege` for the signed-in user instead of refusing.
4. **Networking**: XSAPI on UWP sends its Xbox Live requests through `IXMLHTTPRequest2` (`FreeThreadedXMLHTTP60`),
   which wine-uwp still fails as offline (0003). Replace it with a real implementation over winhttp (BedrockNative's
   is a reference), and add WinRT `MessageWebSocket` for real-time activity.

Why this route over the AF_UNIX broker in the feasibility study: it needs no Wine change (Blockintosh Wine has no
AF_UNIX sockets) and no new long-running broker, it reuses the token, signature and renewal code the GDK game already
proves every day, and the device key and tokens stay in the same pre-auth file, with the same lifetime and protections
as GDK launches. Nothing new is stored, and nothing is logged.

## Licences

The game keeps seeing no licence until the Store side is bridged too. The same pattern applies: the launcher already
verifies the account's Minecraft for Windows licence before a download. A licence answer for the game must come from
Microsoft's licensing service at launch, never be inferred from sign-in. That is a separate step after sign-in works.

## Steps

1. **Done:** launcher plumbing. UWP Play runs `launcher_xbox.prepare_launch` on the profile's UWP prefix, as GDK Play
   does: a linked profile gets the Windows-title pre-auth file (and, for the session only, the refresh token in the
   prefix registry, scrubbed afterwards and on sign-out), WineGDK's `xgameruntime.dll` and the threading delegate in
   the prefix, and `WindowsTitleRenewal` while the game runs. Offline profiles get none of it.
2. **Done:** the broker (`dlls/twinapi.appcore/xbox_bridge.c`, patches/uwp 0003). It signs in silently once through
   `IXUserBase` (`QueryApiImpl`, `{01acd177-…}`), answers each token request with
   `XUserGetTokenAndSignatureUtf16Async` (URL, method, `RequestHeaders`, `RequestBody`, `ForceRefresh`), and fills the
   response's claims (XboxUserId, gamertags, AgeGroup, Privileges from `XUserCheckPrivilege`). `FindAccountAsync`
   returns the signed-in account, and gamingtcui's privilege checks ask the same account through the exported
   `BlockintoshCheckXboxPrivilege`. `tools/uwp-probes/token_broker_probe.c` checks it: with no session the request
   ends signed out, and with an invalid one xgameruntime refuses (`0x80070002`) and it ends signed out too, with no
   crash or hang.
3. **Done:** real HTTP (patches/uwp 0004). The first live test showed the game's Sign In stopping before it asked for a
   token: wine-uwp's `IXMLHTTPRequest2` failed every request as offline, and the game's first step is Minecraft's service
   discovery (`client.discovery.minecraft-services.net`) and PlayFab. msxml3 now has a real asynchronous
   `FreeThreadedXMLHTTP60` over WinHTTP, adapted from BedrockNative/WineGDK. `tools/uwp-probes/xhr2_probe.c` reaches
   discovery (200), PlayFab and Xbox title management (200) from a UWP prefix.
   The second live test then failed with Minecraft's "Mooshroom" error: WinHTTP couldn't decode compressed responses
   (`inflate failed -3: incorrect header check`). patches/uwp 0005 ports BedrockNative's WinHTTP fixes: raw DEFLATE
   under `Content-Encoding: deflate`, the compressed input position across partial reads, and consuming chunk framing
   left after a compressed body so the next response on a reused connection doesn't start with it. WinHTTP joins the
   UWP DLLs.
   With that fixed the game came up online as a guest (PlayFab, Marketplace, persona), but Sign In still never asked
   the broker for a token: no `WebAuthenticationCoreManager` activation at all. The game's Xbox Live library
   (`xsapi.dll`, XAL) reads device facts as it starts, and two of them failed:
   `NetworkInformation.GetConnectionProfiles` (`E_NOTIMPL`) and `Windows.System.Power.PowerManager` (not
   registered). patches/uwp 0006 lists the internet connection profile and adds a PowerManager that reports the power
   state from `GetSystemPowerStatus`. `tools/uwp-probes/xal_startup_probe.c` checks both in a UWP prefix.
   Sign In then reached the broker and got the player's account and token, but the game answered "Drowned".
   patches/uwp 0007 returns results as Windows does: no `ResponseError` on success, and the
   `UserSettingsRestrictions`, `UserEnforcementRestrictions` and `UserTitleRestrictions` claims. With it, Sign In
   works: the broker answered every token request, and Xbox Live (profile, people hub, presence, achievements, privacy,
   stats, session directory), Realms and PlayFab all answered 200. `WINEDEBUG=trace+webauth` shows which results,
   responses, accounts and property keys the game reads, never a token, signature or claim value. The string map no
   longer logs inserted values.
4. WebSockets (`MessageWebSocket`) for real-time activity: still offline.
5. Live test with a real account: sign-in, gamertag in the game, friends list, a server join, Realms.
