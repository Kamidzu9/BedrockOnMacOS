/* Filled with actual Wine methods by scripts/probe-fullscreen-controls.py.
 * Model AppKit state without opening a game or changing desktop presentation. */
#import <AppKit/AppKit.h>
#include <stdio.h>
static BOOL capture_displays_for_fullscreen, cursor_clipping_locks_windows;
static int topmost_float_inactive;
#define TOPMOST_FLOAT_INACTIVE_ALL 1
#define TOPMOST_FLOAT_INACTIVE_NONFULLSCREEN 2
static NSUInteger checks, failures;
#define CHECK(value) do { checks++; if (!(value)) { failures++; fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#value); } } while (0)
@class WineWindow;
@interface ProbeApp : NSObject
@property BOOL active;
@property(strong) NSArray *windows;
@property NSApplicationPresentationOptions presentationOptions;
@property NSApplicationActivationPolicy activationPolicy;
@property(strong) id windowsMenu;
- (BOOL)isActive;
- (id)windowWithWindowNumber:(NSInteger)number;
@end
@implementation ProbeApp
- (BOOL)isActive { return self.active; }
- (id)windowWithWindowNumber:(NSInteger)number { (void)number; return nil; }
@end
static ProbeApp *probeApp;
#define NSApp probeApp
static BOOL needsWineMenus(void) { return MENU_GUARD; }
@interface WineApplicationController : NSObject {
    BOOL displaysCapturedForFullscreen, fullscreenPresentationActive;
    NSApplicationPresentationOptions savedFullscreenPresentationOptions;
    NSDictionary *originalDisplayModes;
}
@property BOOL areDisplaysCaptured;
@property NSUInteger levelUpdates;
+ (instancetype)sharedController;
- (void)updateFullscreenWindows;
- (void)adjustWindowLevels;
@end
@interface ProbeBaseWindow : NSObject
@property NSWindowStyleMask styleMask;
@property NSWindowCollectionBehavior collectionBehavior;
@property(strong) id parentWindow;
@property(strong) id screen;
@property NSUInteger toggleCount;
- (void)toggleFullScreen:(id)sender;
- (BOOL)validateMenuItem:(NSMenuItem*)item;
@end
@implementation ProbeBaseWindow
- (void)toggleFullScreen:(id)sender { (void)sender; self.toggleCount++; }
- (BOOL)validateMenuItem:(NSMenuItem*)item { (void)item; return NO; }
@end
@interface ProbeContent : NSObject
- (BOOL)acceptsFirstResponder;
@end
@implementation ProbeContent
- (BOOL)acceptsFirstResponder { return YES; }
@end
@interface WineWindow : ProbeBaseWindow {
    BOOL maximized, fullscreen, enteringFullScreen, exitingFullScreen;
    BOOL hasDeferredWindowStyle, pendingOrderOut;
    NSUInteger deferredWindowStyle;
    NSRect nonFullscreenFrame;
    NSTimeInterval enteredFullScreenTime;
}
@property BOOL disabled, floating, visible, miniaturized, onActiveSpace;
@property(strong) id latentParentWindow;
@property(strong) ProbeContent *contentView;
@property NSRect wine_fractionalFrame;
@property(readonly,getter=isFullscreen) BOOL fullscreen;
- (void)adjustFullScreenBehavior:(NSWindowCollectionBehavior)behavior;
- (void)adjustFeaturesForState;
- (BOOL)isInNativeFullScreen;
- (void)restoreDeferredWindowStyle;
- (void)updateFullscreen;
- (NSInteger)minimumLevelForActive:(BOOL)active;
- (void)windowWillEnterFullScreen:(NSNotification*)notification;
- (void)windowDidEnterFullScreen:(NSNotification*)notification;
- (void)windowDidExitFullScreen:(NSNotification*)notification;
- (void)windowDidFailToEnterFullScreen:(NSWindow*)window;
- (NSApplicationPresentationOptions)window:(NSWindow*)window willUseFullScreenPresentationOptions:(NSApplicationPresentationOptions)options;
@end
@interface ProbeScreen : NSObject
+ (NSArray*)screens;
@end
@implementation ProbeScreen
+ (NSArray*)screens { return @[]; }
@end
#define NSScreen ProbeScreen
static BOOL screen_covered_by_rect(NSRect rect, NSArray *screens) {
    (void)screens; return rect.size.width>=1920 && rect.size.height>=1080;
}
@implementation WineWindow
@synthesize fullscreen;
- (BOOL)isVisible { return self.visible; }
- (BOOL)isMiniaturized { return self.miniaturized; }
- (BOOL)isOnActiveSpace { return self.onActiveSpace; }
- (void)adjustFeaturesForState {}
- (void)makeFirstResponder:(id)view { (void)view; }
- (void)doOrderOut {}
- (NSRect)contentRectForFrameRect:(NSRect)rect { return rect; }
- (void)setFrameAndWineFrame:(NSRect)frame { self.wine_fractionalFrame=frame; }
- (void)windowDidResize:(id)notification { (void)notification; [self updateFullscreen]; }
- (void)setMaximizedForProbe:(BOOL)value { maximized=value; }
- (void)setExitingForProbe:(BOOL)value { exitingFullScreen=value; }
- (void)setEnteringForProbe:(BOOL)value { enteringFullScreen=value; }
- (void)requestStyleForProbe:(NSWindowStyleMask)style {
    NSUInteger currentStyle=self.styleMask;
    NSUInteger newStyle=style | (currentStyle & NSWindowStyleMaskFullScreen);
    STYLE_DEFERRAL
    self.styleMask=newStyle;
}
WINDOW_METHODS
@end
@implementation WineApplicationController
+ (instancetype)sharedController { static id controller; if (!controller) controller=[self new]; return controller; }
- (void)adjustWindowLevels { self.levelUpdates++; }
CONTROLLER_METHOD
@end
int main(void) { @autoreleasepool {
    probeApp=[ProbeApp new]; probeApp.active=YES;
    probeApp.activationPolicy=NSApplicationActivationPolicyRegular;
    CHECK(needsWineMenus());
    probeApp.windowsMenu=[NSObject new]; CHECK(!needsWineMenus());
    probeApp.activationPolicy=NSApplicationActivationPolicyAccessory; CHECK(needsWineMenus());
    probeApp.activationPolicy=NSApplicationActivationPolicyRegular;
    NSApplicationPresentationOptions original=NSApplicationPresentationDisableCursorLocationAssistance;
    probeApp.presentationOptions=original;
    WineApplicationController *controller=[WineApplicationController sharedController];
    WineWindow *window=[WineWindow new]; window.visible=YES; window.onActiveSpace=YES;
    window.contentView=[ProbeContent new]; window.screen=[NSObject new];
    probeApp.windows=@[window];
    window.wine_fractionalFrame=NSMakeRect(-1920,0,1920,1080);
    [window updateFullscreen];
    CHECK(window.fullscreen);
    CHECK([window minimumLevelForActive:YES]<NSMainMenuWindowLevel);
    CHECK(probeApp.presentationOptions & NSApplicationPresentationAutoHideMenuBar);
    CHECK(probeApp.presentationOptions & NSApplicationPresentationAutoHideDock);
    CHECK(!(probeApp.presentationOptions & NSApplicationPresentationHideMenuBar));
    // Repeated game settings toggles must restore the original policy exactly.
    for (int i=0;i<20;i++) {
        [controller updateFullscreenWindows];
        window.wine_fractionalFrame=NSMakeRect(100,100,800,600); [window updateFullscreen];
        CHECK(probeApp.presentationOptions==original);
        window.wine_fractionalFrame=NSMakeRect(-1920,0,1920,1080); [window updateFullscreen];
        CHECK(probeApp.presentationOptions & NSApplicationPresentationAutoHideMenuBar);
    }
    window.onActiveSpace=NO; [controller updateFullscreenWindows]; CHECK(probeApp.presentationOptions==original);
    window.onActiveSpace=YES; [controller updateFullscreenWindows];
    probeApp.active=NO; [controller updateFullscreenWindows]; CHECK(probeApp.presentationOptions==original);
    probeApp.active=YES; [controller updateFullscreenWindows];
    window.miniaturized=YES; [controller updateFullscreenWindows]; CHECK(probeApp.presentationOptions==original);
    window.miniaturized=NO; [controller updateFullscreenWindows];
    window.visible=NO; [controller updateFullscreenWindows]; CHECK(probeApp.presentationOptions==original);
    window.visible=YES; [controller updateFullscreenWindows];
    // Start native fullscreen from a windowed frame. Its controller must no
    // longer treat a transition as a separate Windows fullscreen window.
    window.wine_fractionalFrame=NSMakeRect(100,100,800,600); [window updateFullscreen];
    window.styleMask=NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable;
    window.collectionBehavior=NSWindowCollectionBehaviorParticipatesInCycle;
    [window windowWillEnterFullScreen:nil];
    window.wine_fractionalFrame=NSMakeRect(-1920,0,1920,1080); [window updateFullscreen];
    CHECK(!window.fullscreen); CHECK(probeApp.presentationOptions==original);
    window.styleMask|=NSWindowStyleMaskFullScreen;
    [window windowDidEnterFullScreen:nil];
    [window setMaximizedForProbe:YES];
    [window adjustFullScreenBehavior:NSWindowCollectionBehaviorParticipatesInCycle];
    CHECK(window.collectionBehavior & NSWindowCollectionBehaviorFullScreenPrimary);
    CHECK(window.toggleCount==0);
    [window requestStyleForProbe:NSWindowStyleMaskBorderless];
    CHECK(window.styleMask & NSWindowStyleMaskTitled);
    CHECK(window.styleMask & NSWindowStyleMaskResizable);
    NSMenuItem *exitItem=[[NSMenuItem alloc] initWithTitle:@"Exit Full Screen" action:@selector(toggleFullScreen:) keyEquivalent:@""];
    CHECK([window validateMenuItem:exitItem]);
    [window toggleFullScreen:nil]; CHECK(window.toggleCount==1);
    window.disabled=YES; [window toggleFullScreen:nil]; CHECK(window.toggleCount==1);
    CHECK(![window validateMenuItem:exitItem]); window.disabled=NO;
    NSApplicationPresentationOptions native=[window window:nil willUseFullScreenPresentationOptions:NSApplicationPresentationFullScreen|NSApplicationPresentationHideDock|NSApplicationPresentationHideMenuBar];
    CHECK(native & NSApplicationPresentationFullScreen);
    CHECK(native & NSApplicationPresentationAutoHideToolbar);
    CHECK(native & NSApplicationPresentationAutoHideMenuBar);
    CHECK(native & NSApplicationPresentationAutoHideDock);
    CHECK(!(native & (NSApplicationPresentationHideMenuBar|NSApplicationPresentationHideDock)));
    // Native exit restores the latest requested Windows style, not a permanently
    // forced titled frame. Failed entry must restore deferred decorations too.
    window.styleMask&=~NSWindowStyleMaskFullScreen;
    [window setExitingForProbe:YES];
    [window windowDidExitFullScreen:nil];
    CHECK(!(window.styleMask & NSWindowStyleMaskTitled));
    CHECK(!window.fullscreen); CHECK(probeApp.presentationOptions==original);
    window.styleMask=NSWindowStyleMaskTitled|NSWindowStyleMaskResizable;
    [window setMaximizedForProbe:NO];
    [window windowWillEnterFullScreen:nil]; [window requestStyleForProbe:NSWindowStyleMaskBorderless];
    [window windowDidFailToEnterFullScreen:nil];
    CHECK(!(window.styleMask & NSWindowStyleMaskTitled)); CHECK(![window isInNativeFullScreen]);
    // AppKit can still expose native presentation flags during exit callbacks.
    // A new game fullscreen must not save those as the windowed baseline.
    probeApp.presentationOptions=native;
    window.wine_fractionalFrame=NSMakeRect(-1920,0,1920,1080); [window updateFullscreen];
    CHECK(!(probeApp.presentationOptions & NSApplicationPresentationFullScreen));
    window.wine_fractionalFrame=NSMakeRect(100,100,800,600); [window updateFullscreen];
    CHECK(probeApp.presentationOptions==original);
    // Explicit captured-display behavior must retain its shielding level.
    controller.areDisplaysCaptured=YES;
    CHECK([window minimumLevelForActive:YES]==CGShieldingWindowLevel()+1);
    controller.areDisplaysCaptured=NO;
    printf("%lu checks, %lu failures\n",(unsigned long)checks,(unsigned long)failures);
    return failures ? 1 : 0;
} }
