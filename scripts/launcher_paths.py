"""Keep shipped code/runtime read-only and player data outside the app bundle."""
from pathlib import Path
import os
import json

ROOT = Path(__file__).resolve().parents[1]
PACKAGED = (ROOT / 'bundle.json').is_file() or (ROOT.name == 'backend' and ROOT.parent.name == 'Resources')
if PACKAGED and not (ROOT / 'bundle.json').is_file():
    raise RuntimeError('The bundled runtime manifest is missing. Reinstall Blockintosh.')
PACKAGED_UNIFIED_AUTH = PACKAGED and json.loads((ROOT / 'bundle.json').read_text()).get('unifiedAuth') is True
_data_name = 'Blockintosh-UnifiedAuth-Test' if PACKAGED_UNIFIED_AUTH or os.environ.get('BOM_UNIFIED_AUTH') == '1' else 'BedrockOnMacOS'
DATA = Path(os.environ.get('BOM_DATA_DIR', Path.home() / 'Library/Application Support' / _data_name)).expanduser().resolve()
# An explicit data location isolates development launches too. Keep their
# compiled runtime in the checkout, but put downloads and prefixes together.
USER_STORAGE = PACKAGED or 'BOM_DATA_DIR' in os.environ
ARTIFACTS = DATA if USER_STORAGE else ROOT / 'artifacts'
RUNTIME_ROOT = ROOT / 'runtime' if PACKAGED else ROOT / 'artifacts/runtime'
DIAGNOSTIC = (json.loads((ROOT / 'bundle.json').read_text()).get('diagnosticBuild', False)
              if PACKAGED else os.environ.get('BOM_BUILD_FLAVOR') == 'diagnostic')
ENGINE_VERSION = 'mcsoda-2e65fdd4d801-freeze3' if DIAGNOSTIC else 'blockintosh-wine-5.0-x86_64'
ENGINE_LOCK = 'mcsoda_diagnostic' if DIAGNOSTIC else 'mcsoda_community'

# Storage/CLI IDs. LEGACY_ENGINE is the former name of ENGINE; it is still
# accepted so existing shortcuts, archives and prefixes keep working, and
# launcher_profiles renames the prefix folder on first use.
ENGINE = 'mcsoda-x64'
LEGACY_ENGINE = 'gamehub-x64'
ENGINE_IDS = {'gamehub-fex': '10000074', 'gamehub-10': '10000033'}


def canonical_engine(engine):
    return ENGINE if engine == LEGACY_ENGINE else engine


def engine_root(engine):
    if engine == 'metalsharp-fex':
        from launcher_metalsharp import installed_root
        return installed_root()
    if canonical_engine(engine) == ENGINE:
        return RUNTIME_ROOT / 'wine' if PACKAGED else RUNTIME_ROOT / 'engines' / ENGINE_VERSION
    return RUNTIME_ROOT / 'containers/wine_installations' / ENGINE_IDS[engine]


def default_prefix(engine):
    if USER_STORAGE:
        return DATA / 'default/prefixes' / engine
    # Development keeps one probe prefix per engine; the renamed x64 engine
    # reuses the existing folder, so only packaged data needs migrating.
    names = {ENGINE: 'minecraft-probe-prefix', LEGACY_ENGINE: 'minecraft-probe-prefix',
             'metalsharp-fex': 'minecraft-metalsharp-probe-prefix',
             'gamehub-fex': 'minecraft-fex-probe-prefix', 'gamehub-10': 'minecraft-10-probe-prefix'}
    return ARTIFACTS / names[engine]
