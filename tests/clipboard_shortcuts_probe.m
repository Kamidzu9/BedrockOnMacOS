#import <AppKit/AppKit.h>
#import <IOKit/hidsystem/IOLLEvent.h>
#include <stdio.h>
#include "../native/clipboard_shortcuts.m"

/* Model Wine's event boundary without a live game or the system clipboard. */
@interface WineWindow : NSObject
@end
@implementation WineWindow
@end
@interface WineApplication : NSObject
@property NSMutableArray<NSEvent *> *events;
- (void)sendEvent:(NSEvent *)event;
@end
@implementation WineApplication
- (void)sendEvent:(NSEvent *)event { [self.events addObject:event]; }
@end
@interface BOMProbeEvent : NSObject
@property NSEvent *event;
@property id targetWindow;
@end
@implementation BOMProbeEvent
- (NSWindow *)window { return self.targetWindow; }
- (id)forwardingTargetForSelector:(SEL)selector { return self.event; }
@end

static NSEvent *target(NSEvent *event, id window)
{
    BOMProbeEvent *wrapper = [BOMProbeEvent new];
    wrapper.event = event; wrapper.targetWindow = window;
    return (NSEvent *)wrapper;
}
static int failures, checks;
#define CHECK(value) do { checks++; if (!(value)) { failures++; fprintf(stderr, "Failed line %d: %s\n", __LINE__, #value); } } while (0)

static NSEvent *key(NSEventType type, NSString *letter, unsigned short code, NSEventModifierFlags flags)
{
    return [NSEvent keyEventWithType:type location:NSZeroPoint modifierFlags:flags timestamp:1
        windowNumber:0 context:nil characters:letter charactersIgnoringModifiers:letter isARepeat:NO keyCode:code];
}

int main(void)
{
    @autoreleasepool {
        for (NSNumber *command in @[@(NSEventModifierFlagCommand | NX_DEVICELCMDKEYMASK),
                                    @(NSEventModifierFlagCommand | NX_DEVICERCMDKEYMASK)]) {
            for (NSString *letter in @[@"a", @"c", @"v", @"x", @"y", @"z", @"C"]) {
                BOOL pressed[128] = {0};
                NSEvent *down = key(NSEventTypeKeyDown, letter, 8, command.unsignedLongValue);
                NSEvent *mapped = bom_command_shortcut_event(down, pressed);
                CHECK(mapped != down);
                CHECK(mapped.modifierFlags & NSEventModifierFlagControl);
                CHECK(!(mapped.modifierFlags & (NSEventModifierFlagCommand | NX_DEVICELCMDKEYMASK | NX_DEVICERCMDKEYMASK)));
                CHECK(mapped.keyCode == down.keyCode && [mapped.characters isEqual:letter]);
                CHECK(pressed[8]);
                NSEvent *up = key(NSEventTypeKeyUp, letter, 8, 0); // Command released first.
                CHECK(bom_command_shortcut_event(up, pressed).modifierFlags & NSEventModifierFlagControl);
                CHECK(!pressed[8]);
                CHECK(bom_command_shortcut_event(up, pressed) == up);
            }
        }
        for (NSNumber *flags in @[@0, @(NSEventModifierFlagControl),
                                  @(NSEventModifierFlagCommand | NSEventModifierFlagOption),
                                  @(NSEventModifierFlagCommand | NSEventModifierFlagControl)]) {
            BOOL pressed[128] = {0};
            NSEvent *event = key(NSEventTypeKeyDown, @"v", 9, flags.unsignedLongValue);
            CHECK(bom_command_shortcut_event(event, pressed) == event);
        }
        for (NSString *letter in @[@"q", @"w", @"m", @"f", @"\t", @""]) {
            BOOL pressed[128] = {0};
            NSEvent *event = key(NSEventTypeKeyDown, letter, 1, NSEventModifierFlagCommand);
            CHECK(bom_command_shortcut_event(event, pressed) == event);
        }
        BOOL pressed[128] = {0};
        NSEvent *shift = key(NSEventTypeKeyDown, @"z", 6, NSEventModifierFlagCommand | NSEventModifierFlagShift);
        CHECK(bom_command_shortcut_event(shift, pressed).modifierFlags & NSEventModifierFlagShift);
        NSEvent *outside = key(NSEventTypeKeyDown, @"v", 128, NSEventModifierFlagCommand);
        CHECK(bom_command_shortcut_event(outside, pressed) == outside);

        WineApplication *app = [WineApplication new];
        app.events = [NSMutableArray new];
        WineWindow *window = [WineWindow new];
        install_shortcuts();
        install_shortcuts(); // Idempotent; never wraps itself.
        [app sendEvent:target(key(NSEventTypeKeyDown, @"c", 8, NSEventModifierFlagCommand), window)];
        CHECK(app.events.count == 1 && (app.events.lastObject.modifierFlags & NSEventModifierFlagControl));
        CHECK(shortcut_keys[8]);
        [app sendEvent:target(key(NSEventTypeFlagsChanged, @"", 55, 0), window)];
        CHECK(app.events.count == 3);
        CHECK(app.events[1].type == NSEventTypeKeyUp && app.events[1].keyCode == 8);
        CHECK(app.events[2].type == NSEventTypeFlagsChanged && !(app.events[2].modifierFlags & NSEventModifierFlagControl));
        CHECK(!shortcut_keys[8]);
        NSEvent *plain = target(key(NSEventTypeKeyDown, @"c", 8, 0), window);
        [app sendEvent:plain];
        CHECK(app.events.lastObject == plain);

        [app sendEvent:target(key(NSEventTypeKeyDown, @"v", 9, NSEventModifierFlagCommand), window)];
        [app sendEvent:target(key(NSEventTypeKeyUp, @"v", 9, NSEventModifierFlagCommand), window)];
        CHECK(!shortcut_keys[9]);
        CHECK(app.events.lastObject.type == NSEventTypeFlagsChanged);
        CHECK(app.events.lastObject.modifierFlags & NSEventModifierFlagCommand);
        CHECK(!(app.events.lastObject.modifierFlags & NSEventModifierFlagControl));
        NSEvent *other = target(key(NSEventTypeKeyDown, @"v", 9, NSEventModifierFlagCommand), [NSObject new]);
        [app sendEvent:other];
        CHECK(app.events.lastObject == other);
    }
    printf("Clipboard shortcuts: %d checks, %d failures\n", checks, failures);
    return failures != 0;
}
