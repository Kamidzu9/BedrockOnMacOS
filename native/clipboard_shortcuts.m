/* macOS editing shortcuts for Wine's game window. Clipboard contents continue
 * through Wine's native pasteboard bridge; no clipboard polling or logging. */
#import <AppKit/AppKit.h>
#import <IOKit/hidsystem/IOLLEvent.h>
#import <objc/runtime.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

static BOOL shortcut_keys[128];
static void (*wine_send_event)(id, SEL, NSEvent *);

/* Counts and timing only: never record keys, buttons or pointer coordinates.
 * NSEvent timestamps and systemUptime share the boot-relative clock. This
 * measures delivery to AppKit, not Wine/GameInput delivery or input-to-photon. */
static void trace_input_age(NSEvent *event)
{
    const char *enabled = getenv("BOM_INPUT_LATENCY_TRACE");
    if (!enabled || strcmp(enabled, "1")) return;
    BOOL keyboard = event.type == NSEventTypeKeyDown || event.type == NSEventTypeKeyUp;
    BOOL mouse = event.type == NSEventTypeMouseMoved || event.type == NSEventTypeLeftMouseDragged ||
        event.type == NSEventTypeRightMouseDragged || event.type == NSEventTypeOtherMouseDragged ||
        event.type == NSEventTypeLeftMouseDown || event.type == NSEventTypeLeftMouseUp ||
        event.type == NSEventTypeRightMouseDown || event.type == NSEventTypeRightMouseUp ||
        event.type == NSEventTypeOtherMouseDown || event.type == NSEventTypeOtherMouseUp ||
        event.type == NSEventTypeScrollWheel;
    if (!keyboard && !mouse) return;
    static unsigned counts[2];
    static double totals[2], maxima[2], last;
    double now = NSProcessInfo.processInfo.systemUptime;
    double age = now - event.timestamp;
    if (age < 0 || event.timestamp <= 0) return;
    unsigned kind = keyboard ? 0 : 1;
    counts[kind]++;
    totals[kind] += age;
    if (age > maxima[kind]) maxima[kind] = age;
    if (!last) last = now;
    if (now - last < 1) return;
    fprintf(stderr, "BOM_INPUT_DELIVERY spanSeconds=%.3f keyboardCount=%u keyboardMeanMs=%.3f keyboardMaxMs=%.3f mouseCount=%u mouseMeanMs=%.3f mouseMaxMs=%.3f\n",
        now - last, counts[0], counts[0] ? 1000 * totals[0] / counts[0] : 0,
        1000 * maxima[0], counts[1], counts[1] ? 1000 * totals[1] / counts[1] : 0, 1000 * maxima[1]);
    memset(counts, 0, sizeof(counts));
    memset(totals, 0, sizeof(totals));
    memset(maxima, 0, sizeof(maxima));
    last = now;
}

/* Keep key-up paired even when Command is released before the letter. */
NSEvent *bom_command_shortcut_event(NSEvent *event, BOOL pressed[128])
{
    if (event.type != NSEventTypeKeyDown && event.type != NSEventTypeKeyUp) return event;
    unsigned short code = event.keyCode;
    if (code >= 128) return event;
    BOOL translate = pressed[code];
    if (event.type == NSEventTypeKeyDown && !translate) {
        NSEventModifierFlags flags = event.modifierFlags;
        NSString *key = event.charactersIgnoringModifiers.lowercaseString;
        translate = (flags & NSEventModifierFlagCommand) &&
                    !(flags & (NSEventModifierFlagOption | NSEventModifierFlagControl)) &&
                    key.length == 1 && [@"acvxyz" containsString:key];
        if (translate) pressed[code] = YES;
    }
    if (!translate) return event;
    if (event.type == NSEventTypeKeyUp) pressed[code] = NO;
    NSEventModifierFlags flags = event.modifierFlags;
    flags &= ~(NSEventModifierFlagCommand | NX_DEVICELCMDKEYMASK | NX_DEVICERCMDKEYMASK);
    flags |= NSEventModifierFlagControl | NX_DEVICELCTLKEYMASK;
    return [NSEvent keyEventWithType:event.type location:event.locationInWindow
                     modifierFlags:flags timestamp:event.timestamp windowNumber:event.windowNumber
                           context:nil characters:event.characters
       charactersIgnoringModifiers:event.charactersIgnoringModifiers isARepeat:event.isARepeat keyCode:code];
}

BOOL bom_quit_shortcut(NSEvent *event);  /* game_overlay.m */

static void send_event(id app, SEL selector, NSEvent *event)
{
    if (bom_quit_shortcut(event)) return;
    Class wineWindow = NSClassFromString(@"WineWindow");
    NSEvent *mapped = event;
    if (wineWindow && [event.window isKindOfClass:wineWindow]) {
        trace_input_age(event);
        if (event.type == NSEventTypeFlagsChanged && !(event.modifierFlags & NSEventModifierFlagCommand)) {
            /* AppKit can omit letter key-ups while Command is held. Close
             * those pairs on Command release before restoring physical flags. */
            for (unsigned short code = 0; code < 128; ++code) {
                if (!shortcut_keys[code]) continue;
                NSEvent *up = [NSEvent keyEventWithType:NSEventTypeKeyUp location:event.locationInWindow
                    modifierFlags:(event.modifierFlags | NSEventModifierFlagControl | NX_DEVICELCTLKEYMASK)
                    timestamp:event.timestamp windowNumber:event.windowNumber context:nil characters:@""
                    charactersIgnoringModifiers:@"" isARepeat:NO keyCode:code];
                wine_send_event(app, selector, up);
                shortcut_keys[code] = NO;
            }
        }
        mapped = bom_command_shortcut_event(event, shortcut_keys);
    }
    wine_send_event(app, selector, mapped);
    if (mapped != event && event.type == NSEventTypeKeyUp) {
        /* Wine derives Ctrl state from event flags. Restore physical modifiers
         * after the paired key-up, including early Command release. */
        NSEvent *restore = [NSEvent keyEventWithType:NSEventTypeFlagsChanged
            location:event.locationInWindow modifierFlags:event.modifierFlags timestamp:event.timestamp
            windowNumber:event.windowNumber context:nil characters:@"" charactersIgnoringModifiers:@""
            isARepeat:NO keyCode:event.keyCode];
        wine_send_event(app, selector, restore);
    }
}

static void install_shortcuts(void)
{
    if (wine_send_event) return;
    Class application = NSClassFromString(@"WineApplication");
    if (!application) return;
    Method method = class_getInstanceMethod(application, @selector(sendEvent:));
    if (!method) return;
    wine_send_event = (void (*)(id, SEL, NSEvent *))method_getImplementation(method);
    class_replaceMethod(application, @selector(sendEvent:), (IMP)send_event, method_getTypeEncoding(method));
}

@interface BOMClipboardShortcuts : NSObject
@end
@implementation BOMClipboardShortcuts
+ (void)load
{
    if (!getenv("BOM_GAME_DIR")) return;
    /* Wine's classes load after the injected library. Install when its first
     * window becomes key, before a player can send an editing shortcut. */
    dispatch_async(dispatch_get_main_queue(), ^{
        install_shortcuts();
        [NSNotificationCenter.defaultCenter addObserverForName:NSWindowDidBecomeKeyNotification
            object:nil queue:nil usingBlock:^(__unused NSNotification *note) { install_shortcuts(); }];
        for (NSNotificationName name in @[NSApplicationDidResignActiveNotification, NSWindowDidResignKeyNotification]) {
            [NSNotificationCenter.defaultCenter addObserverForName:name object:nil queue:nil
                usingBlock:^(__unused NSNotification *note) { memset(shortcut_keys, 0, sizeof(shortcut_keys)); }];
        }
    });
}
@end
