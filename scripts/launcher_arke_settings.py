"""Profile-scoped Arke requirements and acknowledged first-run explanations."""
from pathlib import Path
import uuid

import launcher_enhancements as enhancements
import launcher_graphics as graphics
import launcher_fex_features as features
import launcher_fex_metalfx as spatial

NOTICE_KEY = 'arkeSettingsNotices'
ROWS = {
    'fexRayTracing': {'id': 'fexRayTracing', 'title': 'Ray tracing', 'value': 'Enabled',
                     'detail': 'Arke needs Minecraft’s RTX rendering path to render shaders correctly.', 'symbol': 'sun.max'},
    'fexDLSS': {'id': 'fexDLSS', 'title': 'DLSS via MetalFX', 'value': 'Enabled',
                'detail': 'Arke requires the DLSS bridge when using VKD3D or Mullion.', 'symbol': 'sparkles.tv'},
    'fexMetalFXScale': {'id': 'fexMetalFXScale', 'title': 'Spatial upscaling', 'value': 'Off',
                       'detail': 'DLSS now handles upscaling, so the separate spatial scaler is turned off.', 'symbol': 'arrow.up.left.and.arrow.down.right'},
    'metal3Fallback': {'id': 'metal3Fallback', 'title': 'Metal 3 fallback', 'value': 'Enabled',
                       'detail': 'Arke can render incorrectly with GPTK 4’s Metal 4 path. Metal 3 keeps the shader output compatible.', 'symbol': 'square.3.layers.3d'},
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
    return 'fex' if backend in ('fex-vkd3d', 'fex-mullion') else 'gptk4' if backend == 'd3dmetal' else None


def renderer_name(backend):
    return {'fex-vkd3d': 'VKD3D', 'fex-mullion': 'Mullion', 'd3dmetal': 'GPTK 4'}.get(backend, backend)


def prepare(identifier, prefix, game, backend):
    group = family(backend)
    present = detected(prefix, game)
    reply = {'detected': present, 'backend': backend, 'changes': [], 'notice': None}
    if not present or group is None:
        return reply
    settings = graphics.read_settings(identifier)
    updates = {}
    if group == 'fex':
        if not features.enabled(identifier, 'rtx'):
            updates['fexRayTracing'] = True
        if not features.enabled(identifier, 'dlss'):
            updates['fexDLSS'] = True
        if spatial.scale(identifier) != 'off':
            updates['fexMetalFXScale'] = 'off'
    elif not graphics.metal3_fallback(identifier):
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
        rows = [ROWS[key] for key in state.get('settings', []) if key in ROWS]
        if rows:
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
