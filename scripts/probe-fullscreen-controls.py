#!/usr/bin/env python3
"""Test source-derived Wine fullscreen/menu policies without opening a game."""
import argparse
import json
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
ROOT=Path(__file__).resolve().parents[1]

def method(source, signature, fallback=None):
    if signature not in source:
        if fallback is not None: return fallback
        raise RuntimeError('Missing method '+signature)
    start=source.index(signature)
    brace=source.index('{',start)
    depth=1;end=brace+1
    while depth:
        if source[end]=='{': depth+=1
        elif source[end]=='}': depth-=1
        end+=1
    return source[start:end]

def probe(source, arch, metalsharp=False):
    cocoa=(source/'dlls/winemac.drv/cocoa_window.m').read_text()
    app=(source/'dlls/winemac.drv/cocoa_app.m').read_text()
    methods=[]
    signatures=[
        ('- (BOOL) isInNativeFullScreen','- (BOOL)isInNativeFullScreen { return enteringFullScreen || exitingFullScreen || (self.styleMask & NSWindowStyleMaskFullScreen); }'),
        ('- (void) restoreDeferredWindowStyle','- (void)restoreDeferredWindowStyle {}'),
        ('- (void) adjustFullScreenBehavior:',None),
        ('- (NSInteger) minimumLevelForActive:',None),
        ('- (void) updateFullscreen\n',None),
        ('- (void) toggleFullScreen:',None),
        ('- (void) windowWillEnterFullScreen:',None),
        ('- (void) windowDidEnterFullScreen:',None),
        ('- (void) windowDidExitFullScreen:',None),
        ('- (void) windowDidFailToEnterFullScreen:',None),
        ('- (NSApplicationPresentationOptions) window:', '- (NSApplicationPresentationOptions)window:(NSWindow*)window willUseFullScreenPresentationOptions:(NSApplicationPresentationOptions)options { (void)window; return options; }')]
    for sig,fallback in signatures: methods.append(method(cocoa,sig,fallback))
    # validateMenuItem calls two unrelated focus/ordering methods. Keep the real
    # fullscreen-action branch and its original superclass validation result.
    validation=method(cocoa,'- (BOOL) validateMenuItem:')
    validation=validation.replace('        if ([menuItem action] == @selector(makeKeyAndOrderFront:))\n            ret = [self isKeyWindow] || (!self.disabled && !self.noForeground);\n','')
    methods.append(validation)
    style=''
    signature='        if ([self isInNativeFullScreen])\n        {\n            deferredWindowStyle = newStyle;'
    if signature in cocoa: style=method(cocoa,signature)
    menu_guard=re.search(r'if \((\[NSApp activationPolicy\].*)\)\n', app)[1]
    fixture=(ROOT/'tests/fullscreen_controls_probe.m').read_text().replace('WINDOW_METHODS','\n'.join(methods)).replace('STYLE_DEFERRAL',style).replace('CONTROLLER_METHOD',method(app,'- (void) updateFullscreenWindows\n')).replace('MENU_GUARD',menu_guard)
    if metalsharp:
        # The real driver's availability gate disables MetalSharp's automatic
        # promotion for our app hosts. Model only that branch; the production
        # fullscreen/menu/style methods above remain the actual driver source.
        fixture = fixture.replace('@class WineWindow;', '''@class WineWindow;
static BOOL macdrv_cocoa_fullscreen_managed(id window) { (void)window; return NO; }
static void macdrv_cocoa_fullscreen_transition(id w, BOOL a, BOOL b, BOOL c) { (void)w;(void)a;(void)b;(void)c; }
static NSApplicationPresentationOptions macdrv_cocoa_fullscreen_options(id w, NSApplicationPresentationOptions o) { (void)w;return o; }
''')
        fixture = fixture.replace('@property NSRect wine_fractionalFrame;', '''@property NSRect wine_fractionalFrame;
@property NSRect frame;
- (void)postWindowFrameChanged:(NSRect)frame fullscreen:(BOOL)fs resizing:(BOOL)r skipSizeMove:(BOOL)s;
''')
        fixture = fixture.replace('@implementation WineWindow\n', '''@implementation WineWindow
- (void)postWindowFrameChanged:(NSRect)frame fullscreen:(BOOL)fs resizing:(BOOL)r skipSizeMove:(BOOL)s { (void)frame;(void)fs;(void)r;(void)s; }
''')
    with tempfile.TemporaryDirectory(prefix='fullscreen-controls-') as temporary:
        file=Path(temporary)/'probe.m';file.write_text(fixture)
        binary=Path(temporary)/'probe'
        subprocess.run(['xcrun','clang','-arch',arch,'-fobjc-arc','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-unused-variable','-framework','AppKit','-framework','CoreGraphics',str(file),'-o',str(binary)],check=True)
        return subprocess.run([str(binary)],capture_output=True,text=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wine-source',type=Path,required=True)
    parser.add_argument('--arch',default='x86_64',choices=('x86_64','arm64'))
    parser.add_argument('--metalsharp', action='store_true')
    parser.add_argument('--patch', type=Path, help='Integration patch to compare against the original driver')
    args=parser.parse_args()
    patch = args.patch or (ROOT / (json.loads((ROOT / 'sources.lock.json').read_text())['metalsharp_blockintosh']['patch']
                                  if args.metalsharp else 'patches/mcsoda/0010-winemac-fullscreen-controls-and-menu-bar.patch'))
    with tempfile.TemporaryDirectory(prefix='fullscreen-controls-original-') as temporary:
        original=Path(temporary)
        names = set(re.findall(r'^--- a/(.+)$', patch.read_text(), re.M))
        names.update('dlls/winemac.drv/' + name for name in ('cocoa_window.m','cocoa_window.h','cocoa_app.m','cocoa_app.h'))
        for name in names:
            target=original/name;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(args.wine_source/name,target)
        subprocess.run(['git','apply','--reverse',str(patch)],cwd=original,check=True)
        control=probe(original,args.arch,args.metalsharp)
        print('Original control: '+control.stdout.strip())
        if control.returncode==0: raise SystemExit('Original code unexpectedly passed')
    result=probe(args.wine_source,args.arch,args.metalsharp)
    print('Patched: '+result.stdout.strip())
    if result.returncode: print(result.stderr);raise SystemExit(result.returncode)
    print('PASS: repeated settings toggles, native transition/exit controls, deferred styles, menu restore, app/space/minimize and capture policy')
