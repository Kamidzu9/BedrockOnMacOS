"""Profile-scoped Arke requirements and acknowledged first-run explanations."""
from pathlib import Path
import uuid

import launcher_enhancements as enhancements
import launcher_graphics as graphics
import launcher_fex_features as features
import launcher_fex_metalfx as spatial

NOTICE_KEY = 'arkeSettingsNotices'
RTX = {'title': 'Ray tracing', 'value': 'Enabled', 'symbol': 'sun.max',
       'detail': 'Arke needs Minecraft’s RTX rendering path to render shaders correctly.'}
DLSS = {'title': 'DLSS via MetalFX', 'value': 'Enabled', 'symbol': 'sparkles.tv',
        'detail': 'Arke requires the DLSS bridge to render.'}
SPATIAL = {'title': 'Spatial upscaling', 'value': 'Off', 'symbol': 'arrow.up.left.and.arrow.down.right',
           'detail': 'DLSS now handles upscaling, so the separate spatial scaler is turned off.'}
METAL3 = {'title': 'Metal 3 fallback', 'value': 'Enabled', 'symbol': 'square.3.layers.3d'}
# each setting Arke needs, by its profile setting's name
ROWS = {key: {'id': key, **row} for key, row in {
    'fexRayTracing': RTX, 'fexDLSS': DLSS, 'fexMetalFXScale': SPATIAL,
    'mullionRayTracing': RTX, 'mullionDLSS': DLSS, 'mullionMetalFXScale': SPATIAL,
    'gptk4RayTracing': RTX, 'gptk3RayTracing': RTX, 'gptkDLSS': DLSS, 'gptkMetalFXScale': SPATIAL,
    'metal3Fallback': {**METAL3, 'detail': 'GPTK 4 runs Arke on Metal 3 instead of its Metal 4 path.'},
}.items()}
# applied, but not listed on the sheet: turning spatial upscaling off follows from DLSS replacing it
QUIET = {'fexMetalFXScale', 'mullionMetalFXScale', 'gptkMetalFXScale'}
# Metal 3 on every renderer: GPTK 4 by its setting above; the others always run Arke on it
METAL3_ALWAYS = {
    'fex': {'id': 'metal3', **METAL3, 'detail': 'VKD3D-Proton and Mullion always run Arke on Metal 3.'},
    'mullion': {'id': 'metal3', **METAL3, 'detail': 'Mullion always runs Arke on Metal 3.'},
    'gptk3': {'id': 'metal3', **METAL3, 'detail': 'GPTK 3 runs Arke on Metal 3.'},
}


def detected(prefix, game):
    # Match the two ways the launch stage receives client mods: the managed
    # loader overlay, or a manual install directly beside the game.
    overlay = enhancements.root_for(prefix, game, 'levilamina')
    # a disabled LeviLamina loads no mods, so Arke's requirements don't apply
    return ((overlay / 'receipt.json').is_file() and not (overlay / enhancements.DISABLED).exists() and
            (overlay / 'payload/mods/arke/arke.dll').is_file()) or \
           (Path(game) / 'mods/arke/arke.dll').is_file()


def family(backend):
    return {'fex-vkd3d': 'fex', 'fex-mullion': 'fex', 'dxmt': 'mullion', 'd3dmetal': 'gptk4',
            'd3dmetal-gptk3': 'gptk3'}.get(backend)


def renderer_name(backend):
    return {'fex-vkd3d': 'VKD3D', 'fex-mullion': 'Mullion', 'dxmt': 'Mullion', 'd3dmetal': 'GPTK 4',
            'd3dmetal-gptk3': 'GPTK 3'}.get(backend, backend)


def prepare(identifier, prefix, game, backend):
    group = family(backend)
    present = detected(prefix, game)
    reply = {'detected': present, 'backend': backend, 'changes': [], 'notice': None}
    if not present or group is None:
        return reply
    settings = graphics.read_settings(identifier)
    updates = {}
    if group in ('fex', 'mullion'):
        # VKD3D-Proton and Mullion: Minecraft's RTX path, with DLSS via MetalFX doing the upscaling
        if not features.enabled(identifier, 'rtx', group):
            updates[features.setting(group, 'rtx')] = True
        if not features.enabled(identifier, 'dlss', group):
            updates[features.setting(group, 'dlss')] = True
        if spatial.scale(identifier, group) != 'off':
            updates[features.setting(group, 'scale')] = 'off'
    else:
        # GPTK: DLSS via Apple's MetalFX bridge in place of GPTK's spatial upscaling, and GPTK 4 on Metal 3
        import launcher_metalfx as gptk
        if not gptk.ray_tracing(identifier, backend):
            updates[gptk.RAY_TRACING[backend][0]] = True
        if not gptk.enabled(identifier):
            updates[gptk.SETTING] = True
        if gptk.scale(identifier) != 'off':
            updates[gptk.SCALE_SETTING] = 'off'
        if group == 'gptk4' and not graphics.metal3_fallback(identifier):
            updates['metal3Fallback'] = True
    notices = settings.get(NOTICE_KEY, {})
    if not isinstance(notices, dict):
        raise RuntimeError('The Arke settings notice record is invalid.')
    notices = dict(notices)
    state = notices.get(group, {})
    if not isinstance(state, dict):
        raise RuntimeError('The Arke settings notice record is invalid.')
    state = dict(state)
    if updates:
        reply['changes'] = [ROWS[key] for key in updates]
        if state.get('acknowledged') is not True:
            previous = state.get('settings', [])
            state.update(id=state.get('id') or uuid.uuid4().hex,
                         settings=list(dict.fromkeys([key for key in previous if key in ROWS] + list(updates))))
            notices[group] = state
            updates[NOTICE_KEY] = notices
        graphics.save_settings(identifier, updates)
    if state.get('id') and state.get('acknowledged') is not True:
        rows = [ROWS[key] for key in state.get('settings', []) if key in ROWS and key not in QUIET]
        if rows:
            # Metal 4 doesn't let Arke initialize properly: every sheet says it runs on Metal 3
            if group == 'gptk4' and ROWS['metal3Fallback'] not in rows:
                rows.append(ROWS['metal3Fallback'])
            elif group in METAL3_ALWAYS:
                rows.append(METAL3_ALWAYS[group])
            reply['notice'] = {'id': state['id'], 'backend': backend, 'renderer': renderer_name(backend), 'changes': rows}
    return reply


def acknowledge(identifier, backend, notice_id):
    settings = graphics.read_settings(identifier)
    notices = dict(settings.get(NOTICE_KEY, {}))
    group = family(backend)
    state = notices.get(group, {})
    if not group or not notice_id or state.get('id') != notice_id:
        raise RuntimeError('The Arke settings notice changed. Check the selected profile and try again.')
    notices[group] = {**state, 'acknowledged': True}
    graphics.save_settings(identifier, {NOTICE_KEY: notices})
    return {'acknowledged': True}
