// Blockintosh Native: Minecraft for iOS's keyboard and mouse on a Mac.
//
// The game reads the keyboard and mouse through the GameController framework (GCKeyboard, GCMouse), not through
// UIKit's key presses. On the Mac every key press also travels the UIKit responder chain, finds no one to handle it
// and returns to AppKit, which beeps, and which leaves full screen on Esc. In the game's window this marks every key
// press as handled, so nothing beeps and Esc stays in the game. Text fields come first in the responder chain and
// still get their keys, and menu shortcuts (Cmd+Q) are AppKit's before any of this.
//
// The game asks to lock the pointer in play (-prefersPointerLocked), which Mac Catalyst doesn't grant in a window.
// While the game asks for it and its window is the key window of the active app, this hides the cursor, holds it in
// the middle of the game's window and detaches it from the mouse; the game keeps reading the mouse's movement from
// GCMouse. It lets go as soon as the game stops asking (a menu, the inventory, Esc) or the window loses focus.
//
// On by default; BOM_QUIET_KEYS=0 and BOM_POINTER_LOCK=0 turn the two parts off.
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <dlfcn.h>
#import <objc/message.h>
#import <objc/runtime.h>
#import "PearRuntime.h"

static BOOL BOMIsGameWindow(UIWindow *window) {
    Class controller = NSClassFromString(@"minecraftpeViewControllerBase");
    return controller && [window.rootViewController isKindOfClass:controller];
}

#pragma mark Keys

static void BOMQuietKeys(void) {
    for (NSString *name in @[ @"pressesBegan:withEvent:", @"pressesChanged:withEvent:", @"pressesEnded:withEvent:",
                              @"pressesCancelled:withEvent:" ]) {
        SEL selector = NSSelectorFromString(name);
        Method method = class_getInstanceMethod(UIWindow.class, selector);
        if (!method) continue;
        // UIWindow inherits these from UIResponder: add them to UIWindow alone, so every other responder keeps UIKit's.
        IMP original = method_getImplementation(method);
        IMP replacement = imp_implementationWithBlock(^(id self, NSSet *presses, UIPressesEvent *event) {
            if ([self isKindOfClass:UIWindow.class] && BOMIsGameWindow(self)) return;   // handled: the game reads GCKeyboard
            ((void (*)(id, SEL, NSSet *, UIPressesEvent *))original)(self, selector, presses, event);
        });
        if (!class_addMethod(UIWindow.class, selector, replacement, method_getTypeEncoding(method)))
            method_setImplementation(method, replacement);
    }
}

#pragma mark Pointer lock

typedef CGError (*BOMAssociate)(boolean_t);
typedef CGError (*BOMWarp)(CGPoint);
static BOMAssociate gAssociate;
static BOMWarp gWarp;
static BOOL gLocked;

static id BOMAppKitApplication(void) {
    Class cls = NSClassFromString(@"NSApplication");
    return [cls respondsToSelector:@selector(sharedApplication)] ? ((id (*)(id, SEL))objc_msgSend)(cls, @selector(sharedApplication)) : nil;
}

/// The game's AppKit window, when it is the key window of the active app.
static id BOMKeyGameWindow(void) {
    id app = BOMAppKitApplication();
    if (!app || !((BOOL (*)(id, SEL))objc_msgSend)(app, NSSelectorFromString(@"isActive"))) return nil;
    id window = ((id (*)(id, SEL))objc_msgSend)(app, NSSelectorFromString(@"keyWindow"));
    if (!window) return nil;
    for (Class cls = [window class]; cls; cls = class_getSuperclass(cls)) {
        if (strcmp(class_getName(cls), "UINSWindow") == 0) return window;
    }
    return nil;
}

/// The middle of an AppKit window, in the global display coordinates CGWarpMouseCursorPosition takes (top left).
static CGPoint BOMWindowCenter(id window) {
    CGRect frame = ((CGRect (*)(id, SEL))objc_msgSend)(window, NSSelectorFromString(@"frame"));
    Class screen = NSClassFromString(@"NSScreen");
    NSArray *screens = ((NSArray *(*)(id, SEL))objc_msgSend)(screen, NSSelectorFromString(@"screens"));
    CGFloat height = screens.count ? ((CGRect (*)(id, SEL))objc_msgSend)(screens.firstObject, NSSelectorFromString(@"frame")).size.height : 0;
    return CGPointMake(CGRectGetMidX(frame), height - CGRectGetMidY(frame));
}

static void BOMSetLocked(BOOL locked, id window) {
    if (locked == gLocked) return;
    gLocked = locked;
    Class cursor = NSClassFromString(@"NSCursor");
    if (locked) {
        gWarp(BOMWindowCenter(window));
        gAssociate(false);
        ((void (*)(id, SEL))objc_msgSend)(cursor, NSSelectorFromString(@"hide"));
    } else {
        gAssociate(true);
        ((void (*)(id, SEL))objc_msgSend)(cursor, NSSelectorFromString(@"unhide"));
    }
    if (getenv("BOM_DIAGNOSTICS")) PearLog(@"[Blockintosh][input] pointer %@", locked ? @"locked" : @"released");
}

static void BOMUpdatePointerLock(void) {
    id window = BOMKeyGameWindow();
    BOOL wanted = NO;
    if (window) {
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
            if (![scene isKindOfClass:UIWindowScene.class]) continue;
            for (UIWindow *candidate in ((UIWindowScene *)scene).windows) {
                if (!BOMIsGameWindow(candidate)) continue;
                UIViewController *controller = candidate.rootViewController;
                if ([controller respondsToSelector:@selector(prefersPointerLocked)]) wanted = controller.prefersPointerLocked;
            }
        }
    }
    BOMSetLocked(wanted, window);
    if (gLocked) gWarp(BOMWindowCenter(window));   // keep the hidden cursor over the game for its clicks
}

static void BOMStartPointerLock(void) {
    gAssociate = (BOMAssociate)dlsym(RTLD_DEFAULT, "CGAssociateMouseAndMouseCursorPosition");
    gWarp = (BOMWarp)dlsym(RTLD_DEFAULT, "CGWarpMouseCursorPosition");
    if (!gAssociate || !gWarp) return;
    CFRunLoopTimerRef timer = CFRunLoopTimerCreateWithHandler(kCFAllocatorDefault, CFAbsoluteTimeGetCurrent() + 1, 0.1, 0, 0,
                                                              ^(__unused CFRunLoopTimerRef t) { BOMUpdatePointerLock(); });
    CFRunLoopAddTimer(CFRunLoopGetMain(), timer, kCFRunLoopCommonModes);
    // Let go of the mouse the moment the app goes to the background or another app is chosen.
    for (NSString *name in @[ @"NSApplicationWillResignActiveNotification", @"NSWindowDidResignKeyNotification" ]) {
        [NSNotificationCenter.defaultCenter addObserverForName:name object:nil queue:NSOperationQueue.mainQueue
            usingBlock:^(__unused NSNotification *note) { BOMSetLocked(NO, nil); }];
    }
}

__attribute__((constructor)) static void BOMInputInit(void) {
    const char *keys = getenv("BOM_QUIET_KEYS"), *pointer = getenv("BOM_POINTER_LOCK");
    BOOL quietKeys = !(keys && strcmp(keys, "0") == 0), lockPointer = !(pointer && strcmp(pointer, "0") == 0);
    dispatch_async(dispatch_get_main_queue(), ^{
        if (quietKeys) BOMQuietKeys();
        if (lockPointer) BOMStartPointerLock();
        PearLog(@"[Blockintosh][input] quiet keys %@, pointer lock %@", quietKeys ? @"on" : @"off",
                lockPointer && gAssociate ? @"on" : @"off");
    });
}
