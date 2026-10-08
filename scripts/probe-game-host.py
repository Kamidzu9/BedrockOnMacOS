"""Run the GDK ABI probe through the native game process host in an isolated prefix."""
import os
from pathlib import Path
import subprocess
import launcher_game_host

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path.home() / 'Library/Application Support/com.gamemac.www/wine-engine/containers/wine_installations/10000073'
host = launcher_game_host.executable(ENGINE / 'bin/wine')
work = ROOT / 'artifacts/gdk-build'
subprocess.run(['x86_64-w64-mingw32-gcc', str(ROOT / 'tests/gdk_load_probe.c'),
                '-o', str(work / 'gdk_load_probe.exe')], check=True)
log = work / 'game-host-probe.log'
log.unlink(missing_ok=True)
env = dict(os.environ, WINEPREFIX=str(ROOT / 'artifacts/gdk-probe-prefix'),
           WINEDEBUG='-all', WINEDLLOVERRIDES='winemenubuilder.exe=d')
subprocess.run([str(host), str(work / 'gdk_load_probe.exe'), 'xgameruntime.dll',
                'Z:' + str(log).replace('/', '\\')], cwd=work, env=env, check=True, timeout=60)
if 'version range verified' not in log.read_text():
    raise SystemExit('Native game host failed the GDK runtime probe.')
print(log.read_text(), end='')
