# Startup / world-loading freeze investigation — October 20, 2026

The affected tester reportedly uses a MacBook Air with 16 GB RAM and macOS
27.0.1, probably an M4 (possibly M3). The freeze is intermittent at startup or
world loading. Their Minecraft version, locale, selected renderer, recovery
behavior and launch log are not yet available. No cause or fix is established.

## Findings

1. **The linked WineGDK issue is a networking lead, not locale evidence.**
   [Issue 26](https://github.com/Weather-OS/WineGDK/issues/26) describes world
   creation stuck at 0% on Minecraft 1.21.123 / Arch Linux. The maintainer
   attributed it to sign-in and closed it on February 9, 2026, pointing to
   [XNetworking security-information implementation 93bd4ee](https://github.com/Weather-OS/WineGDK/commit/93bd4eed577622522a4292dfd1e841d7dc77bb02).
   Our current local GDK source already has HTTPClientProvider and the URL
   security-information async paths, including the ANSI path and completion
   handling. This is not a finding that every network request succeeds or that
   the affected user's installed binary is current. It does rule out treating
   that old issue as proof that we need DXMT or an English locale.

2. **D3DMetal can create DX11 devices while reporting AMD Compatibility Mode.**
   An isolated probe of the pinned GPTK 4 pair, with D3D12 disabled, returned
   success for D3D11 feature levels 11_0, 11_1, 12_0 and 12_1. The DXGI adapter
   still reported `AMD Compatibility Mode`, vendor `0x1002`. A D3D11 API device
   reporting feature level 12_1 is still a D3D11 API device. Therefore this
   adapter label does not force the D3D12 API. AMD AGS is a separate optional
   game helper; disabling `amd_ags_x64` does not change D3DMetal's adapter
   identity. The DXMT option disables that helper and D3D12, and DXMT itself
   reports the Apple adapter. Earlier wording that conflated AGS with an AMD
   compatibility-mode switch was imprecise.

3. **The latest local DXMT run reached a world, but did not reproduce this report.**
   Local log `launch-20261020T220723.241983Z-a0e9f358.log` selects DXMT, opens
   a world, records player spawn, and exits with Wine status 0. Its watchdog
   reports no two-second frame stall after arming. Footprint grows to
   3,533,547,008 bytes (about 3.29 GiB); the final reported Metal allocation is
   515,555,328 bytes (about 0.48 GiB). The world portion is roughly 45 seconds.
   Growth during loading is not enough to diagnose a leak. No comparison with
   the affected tester's freeze or sustained DXMT memory run exists. The
   watchdog arms after initial drawable acquisition, so it does not rule out
   a hang before the first frame.

4. **Locale propagation is present, but mixed settings deserve measurement.**
   Swift forwards its process environment to the backend, which carries it
   through Xodus and the handoff. The launcher does not currently force a
   locale. The inspected Wine code reads LC_CTYPE / LC_MESSAGES, with Core
   Foundation locale and preferred-language fallbacks on macOS. It is not
   necessary for the launcher to translate every macOS setting into LC_ALL.
   Our new disposable-prefix probe completed all four cases without hanging:

   | Probe environment | Win32 user / system locale | Decimal / date | Zone |
   | --- | --- | --- | --- |
   | Inherited test shell (C.UTF-8) | en-US / en-US | `.` / M/d/yyyy | Central Standard Time |
   | Explicit en_US.UTF-8 | en-US / en-US | `.` / M/d/yyyy | Central Standard Time |
   | Explicit de_DE.UTF-8, Europe/Berlin | de-DE / de-DE | `,` / d.M.yyyy | W. Europe Standard Time |
   | German CTYPE, numeric/time; English messages; Europe/Berlin | en-US / de-DE | `.` / M/d/yyyy | W. Europe Standard Time |

   The mixed case shows that LC_NUMERIC / LC_TIME do not independently dictate
   Win32 user formatting in a fresh prefix. This is an observable behavior,
   not proof of a Bedrock parsing bug. The inherited case is the diagnostic
   shell's environment, not a capture of the affected user's Finder launch.
   A prefix with saved regional overrides may behave differently. These are
   Win32 NLS/zone/keyboard API checks, not full WinRT globalization validation
   or a reproduction of a German macOS desktop. No global language, timezone,
   keyboard, player prefix or world was changed.

## Reproduce the diagnostic checks

```sh
python3 -B scripts/probe-runtime-locale.py
python3 -B scripts/probe-graphics.py --backend d3dmetal --d3d11-only --api d3d11 --output artifacts/graphics-investigation/gptk4-dx11-freeze-check
```

Reports are in `artifacts/runtime-locale-probe/summary.json` and
`artifacts/graphics-investigation/gptk4-dx11-freeze-check/summary.json`.
The locale probe creates disposable prefixes and stops only their Wine servers.

## Next comparison on the affected Mac

Obtain its persistent launch log and events file, matching the freeze time.
Confirm the installed build, edition/version, backend, profile and whether it
recovers. Existing logs include the OS/build, renderer overrides, process
status and frame/memory diagnostics. Subsequent launches now also allowlist
LANG, LANGUAGE, relevant LC_* variables and TZ, without dumping arbitrary
environment variables. Unset values do not imply English: Wine can use its
macOS fallbacks and prefix settings.

Use the same game/world/settings for each comparison. First compare normal
GPTK with its DX11-only path (`--graphics d3dmetal --disable-d3d12 --disable-ags`
in the existing experimental launcher, using an explicitly isolated test
prefix and normal game arguments). This changes the API without also changing
the translator. Compare DXMT separately. Test an explicit en_US.UTF-8 child
locale separately only if the captured settings make that hypothesis relevant.
Keep the timezone and keyboard unchanged for that comparison. A setting change
that avoids an intermittent freeze once is not sufficient to identify its cause.

No locale-forcing preference or global locale change was added. The existing
macOS 27 Metal 3 fallback addresses a documented purple/transparent UI problem;
that visual issue should not be assumed to explain this startup/loading freeze.

## Longer local DXMT test — October 20, 2026

Ran Minecraft 1.26.5203.0 through the development launcher on an M4
(Mac16,1), 16 GiB RAM, macOS 27.0.1, at 1800×1024. DXMT supplied D3D11;
D3D12 and the optional AMD AGS helper were disabled. This is a local machine,
not the affected user's MacBook Air.

Recorded 200 memory samples spanning 18 minutes 8 seconds, including shutdown
observation. Created a separate Creative world named **Soak Test**, with
multiplayer disabled, saved it and reloaded it twice. All three world loads
reached player spawn. Approximately 11 minutes 37 seconds had a world loaded
across those sessions, including pause/settings menus; this was not continuous
active gameplay. The original My World was not used.

- No startup/world-loading freeze was reproduced. No two-second watchdog stall
  was recorded before the final Save & Quit returned to the world list.
- Physical footprint peaked at 3.751 GiB; the third world session stayed between
  3.573 and 3.679 GiB. The final sample was 3.613 GiB. Metal allocations peaked
  at 0.444 GiB. This run did not show runaway footprint growth; it cannot rule
  out a slower leak.
- Shutdown was not clean: after the world saved, the native Quit action closed
  the window but left the game process alive. A later watchdog event reported
  a 2.444-second stall during this shutdown observation, after the tested world
  sessions. A three-second stack sample showed the macOS main thread in the
  Cocoa event loop; it does not establish a root cause. The saved test process
  was stopped with SIGTERM, yielding Wine -15 / Xodus 143. Process exit was
  verified. Do not describe this as a clean exit or a completely stall-free run.

Evidence: `artifacts/dxmt-soak-test/summary.json`, `memory.csv`, and
`shutdown.sample.txt`. The persistent launch log is identified in summary.json.
There was no matched GPTK comparison in this longer run, no repeated cold-launch
stress test, and no reproduction of the affected user's locale/network/world.
DXMT passed these local world-loading trials; this does not establish that
switching translators fixes the reported intermittent freeze.

## Forcing an en-US runtime locale (debug only)

`BOM_FORCE_EN_US=1` makes `scripts/wine-handoff.py` run the final x64 Wine
child with `LC_ALL=LANG=en_US.UTF-8` and every other `LC_*`/`LANGUAGE`
variable removed, via `launcher_diagnostics.force_locale`. `TZ` is left alone,
so a Central European tester still reports Berlin times and a timezone-only
cause stays visible.

Nothing else changes: the launcher process, the native game host and the
user's macOS language, formatting and keyboard settings are untouched, and no
preference is written. The variable is recorded in the launch log's
environment allowlist, so a captured log states whether a run was forced.

This is a diagnostic for the reported intermittent startup/world-loading
freeze, not a shipped setting and not a fix. It is only worth running as a
matched A/B against the same profile and world once the affected user's
locale settings and launch log are in hand; a single forced run that does not
freeze proves nothing, because the freeze is intermittent. Remove this
variable once the locale hypothesis is confirmed or ruled out.

Usage:

```sh
BOM_FORCE_EN_US=1 python3 scripts/launch-experiment.py …
```

## Locale research: how a German Mac reaches Minecraft — 2026-10-20

Prompted by the observation that of two MacBook Air testers on macOS 27.0.1, a
test build resolved the freeze for the QWERTY user and not for the QWERTZ one.
This section records what the research established, and what it did not.

### Keyboard layout is a proxy, not a cause

A QWERTZ layout maps physical keys to characters at typing time and is absent
from the path, parsing and rendering code paths. It cannot itself cause a
freeze. It is, however, a reliable correlate: macOS sets the keyboard layout
alongside Region during setup, so "QWERTZ" is a good proxy for "Region =
Germany", and Region is a genuine input to the runtime. The observation was
worth making; the mechanism is Region, not the keyboard.

### Wine falls back to macOS CFLocale when the environment is silent

`dlls/ntdll/unix/env.c` in the pinned Wine source, `init_locale()`:

- `system_locale` comes from `LC_CTYPE`, `user_locale` from `LC_MESSAGES`.
- `unix_to_win_locale()` returns FALSE for an empty or `C` value with no
  `LC_ALL` set, leaving the locale empty.
- An `#ifdef __APPLE__` block then fills an empty `system_locale` from
  **`CFLocaleCopyCurrent()`**, building e.g. `de-DE` from the macOS language
  and country codes.

So with no locale variables in the environment, Wine reports the **macOS
Region** as the Windows system locale to Minecraft. A German Mac yields
`de-DE` with no `LANG` anywhere in the process tree.

This matters because GUI launches are the normal case. An app started from the
Dock, Finder or Spotlight does not inherit a login shell's locale variables.
Confirmed locally: a Dock-launched Blockintosh run recorded
`LANG=LC_ALL=LC_CTYPE=C.UTF-8` with `LC_NUMERIC` unset, and this Mac has no
`LANG` in the shell and nothing in `launchctl`. The `C.UTF-8` values are
Python's PEP 538 C-locale coercion, not a setting of ours.

**Consequence for reading a tester's log:** absent or `C.UTF-8` locale
variables in a captured launch log are *not* evidence that locale is
uninvolved. The CFLocale fallback bypasses the environment entirely. The
earlier env-var probes were run from a terminal, where the variables are
present, so they exercised the opposite path from a real Dock launch. That is
a genuine gap in the earlier work.

### What this does and does not explain

Against the hypothesis: the same `init_locale()` ends with

```c
setlocale( LC_NUMERIC, "C" );  /* FIXME: oleaut32 depends on this */
```

Wine pins `LC_NUMERIC` to `C` inside the Wine process. The common
decimal-comma failure — `strtod("1.5")` stopping at the separator — is
therefore already neutralized for code using the process C locale under Wine.
The most frequently reported locale crash class does not apply here.

What remains open is the **Windows-side** locale: `de-DE` is what Minecraft's
own code, ICU and WinRT globalization see. Date and number formatting, string
collation and locale-keyed resource loading are untested on that path. The
earlier probes covered Win32 only, not WinRT, and Bedrock uses WinRT.

Comparable current reports, as precedent for the class rather than evidence
for this bug:

- cmux #7881 — crash on launch on macOS 27 beta under comma-decimal locales
  (de_DE, fr_FR); the reporter identifies process `LC_NUMERIC` as the trigger
  and fixes it by pinning `LC_NUMERIC` to `C`. Same OS generation as both
  testers. https://github.com/manaflow-ai/cmux/issues/7881
- laufey #125 — a decimal-comma locale makes a parser fail to advance and
  append without bound, ending in process death. This is the one published
  mechanism found that turns a locale mismatch into runaway allocation rather
  than a clean error, which is the shape of a freeze.
  https://github.com/littledivy/laufey/issues/125

No report was found tying a German locale to a Wine hang during Minecraft
world creation. WineGDK #26 remains a Linux reporter with no German locale,
so the symptom is reachable without one and locale cannot be necessary.

### The decisive test, runnable without the tester

Changing this Mac's Region to Germany exercises the CFLocale fallback exactly
as the affected user hits it, with no log from them required:

1. System Settings → General → Language & Region → Region: Germany. Leave the
   keyboard layout alone; it is not the variable under test.
2. Launch Blockintosh **from the Dock**, not a terminal, so no locale
   variables are inherited and the CFLocale path is taken.
3. Repeated cold launches and world creation against an ASCII-path profile.
4. Repeat with `BOM_FORCE_EN_US=1`, which populates the locale variables and
   so suppresses the CFLocale fallback, making this a matched A/B.

A reproduction under German Region that disappears under the forced locale
would establish the cause. Both arms clean after a dozen cold launches moves
locale down the list and the observed lingering-process and shutdown-stall
behavior up. Because the freeze is intermittent, neither arm proves anything
from a single run.

### Correction: the CFLocale fallback does not fire in our launch chain

The subsection above states that a Dock launch leaves the locale variables
empty and so reaches `CFLocaleCopyCurrent()`. Measurement shows that is wrong
for our actual process chain, and the conclusion it supported does not hold.

`unix_to_win_locale()` only consults `LC_ALL` and returns FALSE when the value
is empty or exactly `C`. The value our chain supplies is `C.UTF-8`, which
contains a separator, so it takes the parsing branch instead: the `.` is
treated as a charset delimiter, `buffer` is truncated to `C`, and the function
returns TRUE with `system_locale` set to `"C"`. The POSIX/`C` to `en-US`
mapping is only reached in the no-separator branch, so it never runs. A
non-empty `system_locale` then makes `init_locale()` skip the
`#ifdef __APPLE__` block entirely.

Verified against the pinned source by replicating the function:

```
input C.UTF-8        -> system_locale=C        CFLocale fallback SKIPPED
input C              -> system_locale=(unset)  CFLocale fallback FIRES
input (empty)        -> system_locale=(unset)  CFLocale fallback FIRES
input de_DE.UTF-8    -> system_locale=de-DE    CFLocale fallback SKIPPED
input en_US.UTF-8    -> system_locale=en-US    CFLocale fallback SKIPPED
```

`CFLocaleCopyCurrent()` on a Mac with Region Germany and Deutsch first was
separately confirmed to produce `de-DE`, so the fallback would be meaningful
if it ran. It does not run here.

Python's PEP 538 C-locale coercion is what supplies `C.UTF-8`, and a Dock
launch on a German Mac with no `LANG` set coerces identically. On that path
the macOS Region never reaches the Wine-side Windows locale, and
`system_lcid` ends at the `MAKELANGID( LANG_ENGLISH, SUBLANG_DEFAULT )`
default. Both testers would see the same Wine locale, which removes this
path as the differentiator between them.

Consequences:

- `BOM_FORCE_EN_US` is close to redundant for the Wine-side locale, since
  `C.UTF-8` already yields `C`. It still matters when a tester's environment
  carries a real `de_DE.UTF-8`, which is the only way `de-DE` reaches Wine.
- Reading the tester's launch log is now decisive rather than suggestive. A
  recorded `LC_ALL`/`LC_CTYPE` of `C.UTF-8` means the Wine locale was `C` and
  this whole hypothesis is dead for them. A real `de_DE.UTF-8` means Wine
  reported `de-DE` and the hypothesis is live.
- Still untouched by this correction: native macOS code in the process
  (D3DMetal, Cocoa, the Metal helper) reads `CFLocaleCopyCurrent()` directly
  and does see `de-DE` on a German Mac regardless of environment variables.
  WinRT globalization is likewise not covered by the Win32 path above.

### Measured: the macOS Region does reach Minecraft, through the user locale

The correction above concluded that the macOS Region never reaches the
Wine-side locale. That conclusion was too broad. It is correct only for
`system_locale`; the **user locale** takes a different route and does carry
the Region. Measured with `scripts/probe-runtime-locale.py` on this Mac after
setting Region to Germany and Deutsch first
(`artifacts/runtime-locale-german/summary.json`):

| case | userLocale | systemLocale | decimal | shortDate | keyboardLayout | zoneKey |
|---|---|---|---|---|---|---|
| `inherited` | **de-DE** | en-US | **,** | d.M.yyyy | 00000407 | Central Standard Time |
| `english-us` | en-US | en-US | . | M/d/yyyy | 00000409 | Central Standard Time |
| `german` | de-DE | de-DE | , | d.M.yyyy | 00000407 | W. Europe Standard Time |
| `mixed` | en-US | de-DE | . | M/d/yyyy | 00000409 | W. Europe Standard Time |

The `inherited` case is the one that matters: its only locale variable is the
`LC_CTYPE=C.UTF-8` that Python's coercion supplies, which is exactly the real
Dock-launch condition. Under it Minecraft sees `GetUserDefaultLocaleName` of
`de-DE`, a **comma decimal separator**, `d.M.yyyy` dates and keyboard layout
`0x0407`. So the earlier `C.UTF-8` tracing was right about `system_locale`
(it is `en-US` here, confirming the CFLocale block is skipped) and wrong
about the conclusion drawn from it.

Two consequences:

- The German formatting the tester described reaches the game on a default
  launch, with no locale variables set by anyone. This is a measured fact
  about this configuration, not a hypothesis.
- `BOM_FORCE_EN_US` is not redundant after all. It reproduces the
  `english-us` row, moving the user locale to `en-US` and the decimal
  separator back to `.`, so it is a valid control arm.

Note also `keyboardLayout=00000407`: Wine reports a German keyboard layout
identifier to the game under the inherited case. The QWERTZ correlation is
therefore not purely incidental — the layout identifier is visible to
Minecraft — though no mechanism linking it to a freeze has been established.

Still unestablished: that any of this causes a hang. A comma decimal
separator is visible to the game, but Wine pins its own `LC_NUMERIC` to `C`,
so this affects Windows-side formatting APIs rather than Wine's C runtime.

## German locale soak — 2026-10-20

A first arm of the matched A/B, run on this Mac with Region set to Germany
and Deutsch as the first preferred language. Backend, machine, game version
and world were held identical to the earlier DXMT soak so that locale was the
only deliberate change. Evidence: `artifacts/german-locale-soak/`.

### The arm was genuine

The child environment carried only `LC_CTYPE=C.UTF-8` and `TZ=Europe/Berlin`
— that is, no explicit locale variable, exactly the real Dock-launch
condition. Per the probe table above, that is the `inherited` case, so
Minecraft saw `userLocale=de-DE`, a comma decimal separator, `d.M.yyyy` dates
and keyboard layout `0x0407`.

This was confirmed visually rather than only from the probe. The game's own
UI rendered in German throughout — `Spielen`, `Einstellungen`, `Speichern &
beenden`, `Neue Welt erstellen` — and Marketplace ratings showed German digit
grouping (`163.358` with a dot as the thousands separator). The German
condition genuinely reached the game.

### Result: no reproduction

| | |
|---|---|
| Sampled observation | 9m18s, 88 samples |
| World loads | 3, all reached spawn |
| World creation | 1, reached spawn in under 20s |
| Freeze events | none; watchdog armed at 2.0s, never fired |
| Peak RSS | 2.071 GiB (min 1.684, last 1.963) — no runaway growth |
| Exit | wine 0, xodus 0 |
| Lingering process after quit | none |

Startup, three world loads and a world creation all completed normally. The
world creation is the specific case WineGDK #26 describes hanging at 0%; it
completed in under 20 seconds here.

Two differences from the earlier DXMT soak are worth recording, though
neither is a controlled comparison. That run ended with a lingering process
and a 2.444-second watchdog stall during shutdown; this one exited cleanly
with both stages returning 0 and no process left behind. The quit path also
differed — this run was closed with the window close button rather than the
native Quit menu item — so the shutdown difference may be the quit path
rather than the locale.

### Limits

This is one run of roughly nine minutes against an intermittent fault. It
does not establish that a German locale is harmless; it establishes only that
nine minutes of it on this hardware did not reproduce the freeze. Because
nothing reproduced, the planned `BOM_FORCE_EN_US` control arm has nothing to
contrast against and was not run — a control is only informative once the
experimental arm shows something.

The tester's reported condition is also not exactly this one. They described
Minecraft in English with German formatting, which is the `en-DE` combination
(Region Germany, language English); this run had Deutsch first, so the game
localized to German as well. An `en-DE` arm remains untested.

What this does settle: the German locale demonstrably reaches the game in
full, so any remaining locale hypothesis has to explain why the same
conditions freeze on the tester's Air and not here — different hardware,
different world data, different Minecraft version, or a trigger that is not
locale at all.
