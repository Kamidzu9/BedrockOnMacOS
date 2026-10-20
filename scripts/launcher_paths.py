"""Keep shipped code/runtime read-only and player data outside the app bundle."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
PACKAGED = (ROOT / 'bundle.json').is_file() or (ROOT.name == 'backend' and ROOT.parent.name == 'Resources')
if PACKAGED and not (ROOT / 'bundle.json').is_file():
    raise RuntimeError('The bundled runtime manifest is missing. Reinstall Blockintosh.')
DATA = Path(os.environ.get('BOM_DATA_DIR', Path.home() / 'Library/Application Support/BedrockOnMacOS')).expanduser().resolve()
ARTIFACTS = DATA if PACKAGED else ROOT / 'artifacts'
RUNTIME_ROOT = ROOT / 'runtime' if PACKAGED else ROOT / 'artifacts/runtime'
ENGINE_VERSION = 'mcsoda-v0.1.2-blockintosh-fs4'
ENGINE_LOCK = 'mcsoda_community'
# This remains a storage/CLI ID so existing profiles keep their saves/accounts.
ENGINE_IDS = {'gamehub-fex': '10000074', 'gamehub-10': '10000033'}


def engine_root(engine):
    if engine == 'gamehub-x64':
        return RUNTIME_ROOT / 'wine' if PACKAGED else RUNTIME_ROOT / 'engines' / ENGINE_VERSION
    return RUNTIME_ROOT / 'containers/wine_installations' / ENGINE_IDS[engine]


def default_prefix(engine):
    if PACKAGED:
        return DATA / 'default/prefixes' / engine
    names = {'gamehub-x64': 'minecraft-probe-prefix', 'gamehub-fex': 'minecraft-fex-probe-prefix', 'gamehub-10': 'minecraft-10-probe-prefix'}
    return ARTIFACTS / names[engine]
