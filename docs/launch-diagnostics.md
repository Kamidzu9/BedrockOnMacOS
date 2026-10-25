Current 0.6.5 defaults to `-all,err+all,warn+seh,+bomruntime`, preserving Wine errors
and exception warnings without the routine C++ throw trace flood. Full SEH tracing is
still available explicitly. Final graphics snapshots now include synchronization,
Windows profile/AppData/temp paths and Metal surface configuration.

# Beta launch diagnostics

Build 35 enables Wine SEH exception output by default (`-all,+seh,+bomruntime`).
Existing explicit developer `--debug-channels` selections still override that
default. SEH includes handled exceptions as well as crashes; an exception line
alone does not establish the cause of a failure.

After reproducing a crash, open **Activity → Open launch logs** and collect the
newest `.log` and matching `.events.jsonl` file. They are stored in
`~/Library/Application Support/BedrockOnMacOS/logs/launches/` (or the selected
`BOM_DATA_DIR` during development). The log's exact path also appears in Activity.
Each Play/Editor, Prepare runtime, Repair, and post-download runtime setup operation
creates a separate pair, with private file permissions. Setup and repair logs use
`setup-` and `repair-` filename prefixes in the same directory. The header records
the app version/build, macOS version and process architecture.
Clearing Activity or quitting the launcher does not remove them.

The launcher sends the launch worker's stdout and stderr directly to the log,
including prefix preparation, Xodus, Wine and the Game Mode host. A separate collector drains runtime output and tails the saved file into Activity.
Each runtime log is capped at 16 MiB, including a notice when further output is
being discarded. The beginning of the session is retained; output after the cap
is not saved or shown in Activity. Structured exit events remain in the separate
`.events.jsonl` file, capped at 1 MiB with only complete JSON records retained.
Background Wine services can keep writing after the monitored
process exits without blocking relaunch or bypassing the size cap.
Before creating a session, cleanup reserves space among the newest 20 session logs
and removes older logs with their matching event files. Active capture processes
hold a lock and are skipped, so more than 20 sessions can remain while active.
Existing oversized logs are removed when they age out of this retention window.
The log is local; Blockintosh does not upload it automatically.

Home directories with a trailing dot (for example `/Users/jaire./`) can make
Wine prefix initialization fail with `could not load kernel32.dll, status
c0000135` (exit 53). Embedded dots such as `jai.re` did not reproduce this.
The launcher gives affected prefixes a stable symlink beneath the current
user's private `/private/tmp/blockintosh-wine-<uid>/` directory. The actual
prefix and worlds stay in their original location. The alias is recreated
after temporary-directory cleanup; it must not be resolved before passing it
to Wine. Registry imports and profile shutdown use the same alias.

Immediately before the final Wine/Game Mode host spawn, `child-graphics` records
the selected backend, actual child executable, DLL search paths and overrides,
GPTK bridge, `D3DM_MTL4`, HUD, HiDPI, pacing and injected libraries, plus `WINEDEBUG`.
Unset variables are explicit `null` values. This snapshot is taken after the
native picker and pacing helper prepare the environment. It uses an allowlist,
not a dump of account tokens or the process's complete environment. Paths and
raw runtime output may still contain personal information; inspect files before
posting them publicly.

`process-exit` events record Wine and Xodus separately, including the raw POSIX
return code and its shell status. For example, `returncode: -11`, `signal:
SIGSEGV`, `shellStatus: 139` identifies signal termination. Python and the launcher
preserve the nonzero child status instead of replacing it with 1; raw signal
values remain in the event file. These are operating-system process statuses,
not a reconstruction of a full 32-bit Windows exception code; consult the SEH
output for that code. Xodus also reports its handoff's exit/signal and returns
128 plus the signal rather than success when that handoff is killed.

A Gaming Services retry shares the session log but has a new attempt identifier.
An earlier attempt's Wine exit cannot override the current attempt. Failure
before Wine starts has an Xodus exit and no Wine exit or child graphics snapshot.
These diagnostics help identify the tester's failure; they do not establish
that their crash is fixed.

## Runtime setup failures

Setup helpers use `-all,err+all,warn+seh` independently of the game's selected
debug channels. Wine initialization (`wineboot -u`), user identification
(`whoami.exe`), registry imports, and GameInput runtime/service registration
report their stage, timeout, and raw exit status. Wine initialization output and
user-identification stderr now reach Activity and the persistent log. Captured
user-identification stdout is also shown if that helper fails or times out.
Previously these two helpers discarded output in temporary files, leaving only
the executable path and a generic exit status. Failed initialization still does
not write the runtime-complete marker, so preparation remains retryable.

The October 19 reports show two different paths. The setup failures stop after
the Runtime/Graphics/Prefix line, before registry or game startup output. The
older diagnostics cannot identify the exact Wine helper or its underlying error.
The longer game log reaches `BOM_RUNTIME_INITIALIZED`, handles a
`hresult_class_not_registered` exception, then raises `hresult_not_implemented`
and terminates through the unimplemented `combase.RoFailFastWithErrorContext`
export. The fatal export is an error-reporting endpoint; the log does not name
the original unsupported WinRT call. Its Metal 3 fallback value is `0` (off).
These logs do not establish a graphics crash or a Gaming Services version mismatch.

To identify that WinRT call on a developer reproduction, the service's Play
command accepts
`--debug-channels=-all,err+all,warn+seh,+combase,+wintypes,+twinapi,+textinput,+coreinputview`.
This records activation classes and the companion modules' stub diagnostics.
Keep the complete log and matching event file; a copied debugger excerpt can
omit the API failure preceding fail-fast.

Local verification on Apple M1 / macOS 27.0.1 passed fresh and repeated complete
runtime setup using the launcher's Python environment and the licensed game's
GameInput payload in a disposable prefix. The companion WinRT lifecycle probe
reported zero failures against the current community mcSoda runner. These checks
exercise preparation and the probed APIs; they do not reproduce either tester's
Minecraft crash or establish M2 Pro / M4 Pro gameplay compatibility.

Metal presentation diagnostics include `BOM_METAL_WINDOW`: native macOS
fullscreen, full display coverage, window/layer opacity and drawable dimensions.
These fields are read on the AppKit main thread and logged only when changed.
They describe configuration, not the compositor’s actual Direct/Composited choice.
