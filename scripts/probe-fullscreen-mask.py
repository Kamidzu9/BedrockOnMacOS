#!/usr/bin/env python3
"""Exercise Wine's actual fullscreen mask code without launching a game/window."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def section(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


def probe(source, *, original=False):
    window = (source / 'dlls/winemac.drv/window.c').read_text()
    cocoa = (source / 'dlls/winemac.drv/cocoa_window.m').read_text()
    header = (source / 'dlls/winemac.drv/macdrv_cocoa.h').read_text()
    if original:
        window = window.replace('''        /* The mask is drawn in content-view coordinates, not desktop coordinates.
         * Keep the real window/monitor origins intact for input and positioning. */
        if (!CGRectIsEmpty(rect))
            rect = CGRectOffset(rect, -data->rects.visible.left, -data->rects.visible.top);
''', '')
        cocoa = cocoa.replace('[window setMask:cgrect_mac_from_win(rect)];', '[window setMask:rect];')
        # The MetalSharp port uses the same transform with a shorter comment.
        window = window.replace('''        if (!CGRectIsEmpty(rect))
            rect = CGRectOffset(rect, -data->rects.visible.left, -data->rects.visible.top);
''', '')
    mask = '    - (void) setMask:(CGRect)rect' + section(cocoa, '    - (void) setMask:(CGRect)rect', '\n\n\n    /*')
    bridge = 'void macdrv_set_window_mask' + section(cocoa, 'void macdrv_set_window_mask', '\n/***********************************************************************')
    conversion = 'static inline CGRect cgrect_mac_from_win' + section(header, 'static inline CGRect cgrect_mac_from_win', '\nstatic inline CGRect cgrect_win_from_mac')
    update = '    if (fullscreen || fullscreen != data->fullscreen)' + section(window, '    if (fullscreen || fullscreen != data->fullscreen)', '\ndone:')
    fixture = r'''
#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
#include <stdio.h>
static BOOL retina_on;
typedef struct { int left, top, right, bottom; } RECT;
static BOOL EqualRect(const RECT *a, const RECT *b) { return !memcmp(a,b,sizeof(*a)); }
static CGRect cgrect_from_rect(RECT r) { return CGRectMake(r.left,r.top,r.right-r.left,r.bottom-r.top); }
@interface MaskContent : NSObject
@property(strong) CALayer *layer;
@end
@implementation MaskContent
@end
@interface WineWindow : NSObject
@property(strong) MaskContent *contentView;
@property(strong) CAShapeLayer *contentViewMaskLayer;
@end
@implementation WineWindow
MASK
@end
typedef WineWindow *macdrv_window;
#define OnMainThread(block) (block)()
CONVERSION
BRIDGE
struct window_data { struct { RECT window, visible; } rects; macdrv_window cocoa_window; BOOL fullscreen; };
static void update(struct window_data *data, BOOL fullscreen) {
UPDATE
}
int main(void) { @autoreleasepool {
    (void)cgrect_mac_from_win(CGRectZero);
    int cases = 0, failures = 0;
    // Native fullscreen with Windows decorations outside the visible frame is
    // the reported strip case. Inset rectangles also verify intentional bars.
    for (int dpi=0; dpi<2; dpi++) for (int layout=0; layout<6; layout++) for (int inset=-8; inset<=8; inset+=16) {
        retina_on=dpi;
        double scale=dpi ? 2 : 1;
        int origins[][2]={{0,0},{-1920,0},{1800,0},{0,-1080},{0,1169},{-1920,-1080}};
        int x=origins[layout][0]*scale, y=origins[layout][1]*scale, w=1920*scale, h=1080*scale;
        struct window_data data={ .rects={{x+inset,y+inset,x+w-inset,y+h-inset},{x,y,x+w,y+h}} };
        WineWindow *window=[WineWindow new];
        window.contentView=[MaskContent new]; window.contentView.layer=[CALayer layer];
        window.contentView.layer.bounds=CGRectMake(0,0,1920,1080);
        data.cocoa_window=window;
        update(&data,YES);
        CGPathRef path=window.contentViewMaskLayer.path;
        for (int py=1; py<1080; py+=17) for (int px=1; px<1920; px+=19) {
            BOOL black=path && CGPathContainsPoint(path,NULL,CGPointMake(px+0.25,py+0.25),false);
            double border=inset/scale;
            BOOL expected=inset>0 && (px+0.25<border || px+0.25>1920-border || py+0.25<border || py+0.25>1080-border);
            if (black!=expected) failures++;
        }
        // Leaving fullscreen must remove all overlay bars.
        update(&data,NO);
        if (window.contentViewMaskLayer) failures++;
        cases++;
    }
    printf("%d layouts, %d mismatched mask samples\n",cases,failures);
    return failures ? 1 : 0;
} }
'''
    for key, value in [('MASK', mask), ('CONVERSION', conversion), ('BRIDGE', bridge), ('UPDATE', update)]:
        fixture = fixture.replace(key, value)
    with tempfile.TemporaryDirectory(prefix='blockintosh-mask-') as temporary:
        path = Path(temporary) / 'mask.m'
        binary = Path(temporary) / 'probe'
        path.write_text(fixture)
        subprocess.run(['xcrun', 'clang', '-fobjc-arc', '-Wall', '-Wextra', '-Werror',
                        '-framework', 'Foundation', '-framework', 'QuartzCore', '-framework', 'CoreGraphics', str(path), '-o', str(binary)], check=True)
        return subprocess.run([str(binary)], check=False).returncode


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wine-source', type=Path, required=True)
    args = parser.parse_args()
    if probe(args.wine_source, original=True) == 0:
        raise SystemExit('Original-code control unexpectedly passed')
    if probe(args.wine_source):
        raise SystemExit('Patched mask failed')
    print('PASS: original bug reproduced; patched mask and fullscreen-exit cleanup pass.')
