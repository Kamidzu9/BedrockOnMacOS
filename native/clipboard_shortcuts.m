/* macOS editing shortcuts for Wine's game window. Clipboard contents continue
 * through Wine's native pasteboard bridge; no clipboard polling or logging. */
#import <AppKit/AppKit.h>
#import <IOKit/hidsystem/IOLLEvent.h>
#import <objc/runtime.h>
#include <stdlib.h>
#include <string.h>

static BOOL shortcut_keys[128];
static void (*wine_send_event)(id, SEL, NSEvent *);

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

static void send_event(id app, SEL selector, NSEvent *event)
{
    Class wineWindow = NSClassFromString(@"WineWindow");
    NSEvent *mapped = event;
    if (wineWindow && [event.window isKindOfClass:wineWindow]) {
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
