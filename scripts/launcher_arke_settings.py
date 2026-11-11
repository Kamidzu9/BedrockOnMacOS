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
# Arke's shaders replace the renderer Minecraft's DLSS works in, so DLSS never loads under Arke: MetalFX upscaling at
# 1.75x, unsharpened, stands in for it on every renderer
SCALE, SHARPNESS = '1.75', '0'
# shown as DLSS: 1.75x renders at 57% of the display, DLSS Balanced's scale
METALFX = {'title': 'DLSS', 'value': 'On', 'symbol': 'sparkles.tv', 'detail': 'Balanced preset.'}
DLSS_OFF = {'title': 'DLSS', 'value': 'Off', 'symbol': 'sparkles.tv', 'detail': 'MetalFX upscaling takes its place.'}
SHARPENING = {'title': 'MetalFX sharpening', 'value': 'Off', 'symbol': 'wand.and.stars', 'detail': 'Arke’s shaders look right unsharpened.'}
METAL3 = {'title': 'Metal 3 fallback', 'value': 'Enabled', 'symbol': 'square.3.layers.3d'}
# each setting Arke needs, by its profile setting's name
ROWS = {key: {'id': key, **row} for key, row in {
    'fexRayTracing': RTX, 'fexDLSS': DLSS_OFF, 'fexMetalFXScale': METALFX, 'fexMetalFXSharpness': SHARPENING,
    'mullionRayTracing': RTX, 'mullionDLSS': DLSS_OFF, 'mullionMetalFXScale': METALFX, 'mullionMetalFXSharpness': SHARPENING,
    'gptk4RayTracing': RTX, 'gptk3RayTracing': RTX, 'gptkDLSS': DLSS_OFF, 'gptkMetalFXScale': METALFX,
    'gptkMetalFXSharpness': SHARPENING,
    'metal3Fallback': {**METAL3, 'detail': 'GPTK 4 runs Arke on Metal 3 instead of its Metal 4 path.'},
}.items()}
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
        # VKD3D-Proton and Mullion: Minecraft's RTX path, upscaled by the renderer's MetalFX
        if not features.enabled(identifier, 'rtx', group):
            updates[features.setting(group, 'rtx')] = True
        if features.enabled(identifier, 'dlss', group):
            updates[features.setting(group, 'dlss')] = False
        if spatial.scale(identifier, group) != SCALE:
            updates[features.setting(group, 'scale')] = SCALE
        if spatial.sharpness(identifier, group) != SHARPNESS:
            updates[features.setting(group, 'sharpness')] = SHARPNESS
    else:
        # GPTK: ray tracing, Blockintosh's MetalFX upscaling of D3DMetal, and GPTK 4 on Metal 3
        import launcher_metalfx as gptk
        if not gptk.ray_tracing(identifier, backend):
            updates[gptk.RAY_TRACING[backend][0]] = True
        if gptk.enabled(identifier):
            updates[gptk.SETTING] = False
        if gptk.scale(identifier) != SCALE:
            updates[gptk.SCALE_SETTING] = SCALE
        if gptk.sharpness(identifier) != SHARPNESS:
            updates[gptk.SHARPNESS_SETTING] = SHARPNESS
        if group == 'gptk4' and not graphics.metal3_fallback(identifier):
            updates['metal3Fallback'] = True
    if group in ('fex', 'mullion'):
        required = [features.setting(group, 'rtx'), features.setting(group, 'scale')]
    else:
        import launcher_metalfx as gptk
        required = [gptk.RAY_TRACING[backend][0], gptk.SCALE_SETTING] + (['metal3Fallback'] if group == 'gptk4' else [])
    notices = settings.get(NOTICE_KEY, {})
    if not isinstance(notices, dict):
        raise RuntimeError('The Arke settings notice record is invalid.')
    notices = dict(notices)
    # The sheet comes up on every Arke launch with everything Arke runs with on this renderer, so switching renderers
    # or launching again always says so; 'updated' tells it whether this launch changed any of them.
    notice_id = uuid.uuid4().hex
    notices[group] = {'id': notice_id}
    reply['changes'] = [ROWS[key] for key in updates]
    graphics.save_settings(identifier, {**updates, NOTICE_KEY: notices})
    rows = [ROWS[key] for key in required]
    if group in METAL3_ALWAYS:
        rows.append(METAL3_ALWAYS[group])
    reply['notice'] = {'id': notice_id, 'backend': backend, 'renderer': renderer_name(backend),
                       'updated': bool(updates), 'changes': rows}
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
