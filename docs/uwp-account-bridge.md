# Windows 10 Edition (UWP): in-game account bridge — plan

Status: design, 2026-11-28. The Windows 10 Edition experiment (see [uwp-feasibility.md](uwp-feasibility.md)) runs
without Xbox sign-in: its token broker answers "no Xbox account signed in" and nothing is made up. This is how the
game gets the player's real Xbox account.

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

1. Launcher plumbing for UWP launches: pre-auth file, xgameruntime in the UWP prefix, renewal thread.
2. twinapi.appcore broker over `IXUserImpl`, with tests in a scratch prefix (probe program: a `WebTokenRequest` for
   `https://xboxlive.com` returns a token and signature for the linked account).
3. Real `IXMLHTTPRequest2`, then WebSockets.
4. Live test: sign-in, friends list, a server join, Realms.
