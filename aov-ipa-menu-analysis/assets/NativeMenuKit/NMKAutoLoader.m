// Optional framework entry point. Original code; public UIKit APIs only.
// Add to a dynamic framework target to opt into automatic menu installation.
// Exclude from a source-integrated app target that installs its menu explicitly.
#import "NMKFeatureRegistry.h"

static const NSInteger NMKBootstrapVersion = 2;

static void NMKEvent(NSString *stage, NSInteger errorCode) {
    // No config values, paths, device identifiers, credentials or game state.
    NSLog(@"[NativeMenuKit v%ld] stage=%@ code=%ld", (long)NMKBootstrapVersion, stage, (long)errorCode);
}

static BOOL NMKAdapterError(NSError **error, NSInteger code, NSString *message) {
    if (error) *error = [NSError errorWithDomain:@"NativeMenuKit.Adapter" code:code
                                      userInfo:@{NSLocalizedDescriptionKey: message}];
    return NO;
}

static BOOL NMKWindowHasActiveContext(UIWindow *window) {
    if (!window) return NO;
    if (window.windowScene) return window.windowScene.activationState == UISceneActivationStateForegroundActive;
    UIApplication *application = UIApplication.sharedApplication;
    return application.applicationState == UIApplicationStateActive && application.connectedScenes.count == 0;
}

static NSArray<UIWindow *> *NMKLegacyWindows(UIApplication *application) {
    // Public legacy lifecycle fallback only. Scene-based apps never use this.
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    NSArray<UIWindow *> *windows = application.windows;
#pragma clang diagnostic pop
    return windows;
}

@interface NMKWindowSession : NSObject
@property (nonatomic, weak) UIWindow *window;
@property (nonatomic, weak) UIViewController *host;
@property (nonatomic, strong) NMKMenuController *menu;
@property (nonatomic, strong) NMKFeatureContext *featureContext;
@property (nonatomic, strong) NMKFeatureRegistry *registry;
- (instancetype)initWithWindow:(UIWindow *)window;
- (BOOL)hasVisibleHost;
- (BOOL)installData:(NSData *)data featureManifestData:(NSData *)manifestData error:(NSError **)error;
- (BOOL)applyIdentifier:(NSString *)identifier value:(id)value error:(NSError **)error;
- (void)invalidate;
@end

@implementation NMKWindowSession
- (instancetype)initWithWindow:(UIWindow *)window {
    self = [super init];
    if (self) { _window = window; _host = window.rootViewController; }
    return self;
}
- (BOOL)hasVisibleHost {
    UIWindow *window = self.window; UIViewController *host = self.host;
    return window && host && !window.hidden && window.alpha > 0.01 &&
        window.rootViewController == host && host.isViewLoaded && host.view.window == window &&
        NMKWindowHasActiveContext(window);
}
- (BOOL)installData:(NSData *)data featureManifestData:(NSData *)manifestData error:(NSError **)error {
    if (![self hasVisibleHost]) return NMKAdapterError(error, 10, @"Host is not visible in an active window context.");
    self.featureContext = [[NMKFeatureContext alloc] initWithHost:self.host];
    __weak typeof(self) weakSelf = self;
    self.menu = [[NMKMenuController alloc] initWithConfigurationData:data changeHandler:
        ^BOOL(NSString *identifier, id value, NSError **callbackError) {
            NMKWindowSession *session = weakSelf;
            if (!session) return NMKAdapterError(callbackError, 10, @"Menu host is no longer available.");
            return [session applyIdentifier:identifier value:value error:callbackError];
        } error:error];
    if (!self.menu) { [self invalidate]; return NO; }
    self.featureContext.menu = self.menu;
    NSDictionary *configuration = [NSJSONSerialization JSONObjectWithData:data options:0 error:error];
    if (![configuration isKindOfClass:NSDictionary.class]) { [self invalidate]; return NO; }
    self.registry = NMKCreateFeatureRegistry(self.featureContext, error);
    if (!self.registry ||
        ![self.registry validateMenuConfiguration:configuration featureManifestData:manifestData error:error] ||
        ![self.registry restoreValues:self.menu.currentValues configuration:configuration error:error] ||
        ![self.menu installInHostViewController:self.host error:error]) {
        [self invalidate]; return NO;
    }
    return YES;
}
- (BOOL)applyIdentifier:(NSString *)identifier value:(id)value error:(NSError **)error {
    if (![self hasVisibleHost]) return NMKAdapterError(error, 10, @"The menu's host is no longer active.");
    return [self.registry applyIdentifier:identifier value:value error:error];
}
- (void)invalidate {
    NSError *error = nil;
    if (self.menu && ![self.menu uninstallWithError:&error]) NMKEvent(@"uninstall_failed", error.code);
    [self.featureContext invalidate];
    self.registry = nil; self.featureContext = nil; self.menu = nil;
}
@end

@interface NMKAutoLoaderManager : NSObject
@property (nonatomic, strong) NSMapTable<UIWindow *, NMKWindowSession *> *sessions;
@property (nonatomic, strong) NSMutableArray<id> *observers;
@property (nonatomic, strong) NSData *configurationData;
@property (nonatomic, strong) NSData *featureManifestData;
@property (nonatomic) NSUInteger generation;
@property (nonatomic) BOOL configurationFailed;
- (void)start;
- (void)requestReconcile;
- (void)reconcile;
@end

@implementation NMKAutoLoaderManager
- (void)start {
    NSAssert(NSThread.isMainThread, @"Bootstrap runs only on main thread.");
    self.sessions = [NSMapTable weakToStrongObjectsMapTable]; self.observers = [NSMutableArray array];
    NMKEvent(@"module_loaded", 0);
    NSBundle *bundle = [NSBundle bundleForClass:NMKMenuController.class];
    NSURL *url = [bundle URLForResource:@"menu" withExtension:@"json"];
    NSError *error = nil;
    self.configurationData = url ? [NSData dataWithContentsOfURL:url options:0 error:&error] : nil;
    if (!self.configurationData) {
        self.configurationFailed = YES; NMKEvent(@"configuration_missing", error ? error.code : 20); return;
    }
    NSURL *manifestURL = [bundle URLForResource:@"features" withExtension:@"json"];
    error = nil;
    self.featureManifestData = manifestURL ? [NSData dataWithContentsOfURL:manifestURL options:0 error:&error] : nil;
    if (!self.featureManifestData) {
        self.configurationFailed = YES; NMKEvent(@"feature_manifest_missing", error ? error.code : 22); return;
    }
    __weak typeof(self) weakSelf = self;
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    NSArray<NSNotificationName> *names = @[
        UIApplicationDidBecomeActiveNotification, UIWindowDidBecomeVisibleNotification,
        UIWindowDidBecomeHiddenNotification, UISceneDidActivateNotification,
        UISceneDidDisconnectNotification
    ];
    for (NSNotificationName name in names) {
        id token = [center addObserverForName:name object:nil queue:NSOperationQueue.mainQueue
                                 usingBlock:^(NSNotification *notification) {
            NMKAutoLoaderManager *manager = weakSelf;
            if (!manager) return;
            if ([notification.name isEqualToString:UISceneDidDisconnectNotification]) {
                UIScene *scene = [notification.object isKindOfClass:UIScene.class] ? notification.object : nil;
                for (UIWindow *window in [[manager.sessions keyEnumerator] allObjects]) {
                    if (scene && window.windowScene == scene) {
                        [[manager.sessions objectForKey:window] invalidate]; [manager.sessions removeObjectForKey:window];
                    }
                }
            }
            [manager requestReconcile];
        }];
        [self.observers addObject:token];
    }
    [self requestReconcile];
}

- (void)requestReconcile {
    if (self.configurationFailed) return;
    NSUInteger generation = ++self.generation;
    // A finite settlement window covers common splash/root transitions.
    // New public lifecycle events start a new bounded window; no perpetual poll.
    NSArray<NSNumber *> *delays = @[@0, @0.25, @0.75, @1.5, @3, @6];
    __weak typeof(self) weakSelf = self;
    for (NSNumber *delay in delays) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(delay.doubleValue * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            NMKAutoLoaderManager *manager = weakSelf;
            if (!manager || manager.generation != generation || manager.configurationFailed) return;
            [manager reconcile];
        });
    }
}

- (void)reconcile {
    UIApplication *application = UIApplication.sharedApplication;
    if (application.applicationState != UIApplicationStateActive) return;
    NSMutableSet<UIWindow *> *visible = [NSMutableSet set];
    NSMutableArray<UIWindow *> *candidates = [NSMutableArray array];
    for (UIScene *scene in application.connectedScenes) {
        if (![scene isKindOfClass:UIWindowScene.class] || scene.activationState != UISceneActivationStateForegroundActive) continue;
        [candidates addObjectsFromArray:[(UIWindowScene *)scene windows]];
    }
    if (application.connectedScenes.count == 0) [candidates addObjectsFromArray:NMKLegacyWindows(application)];
    for (UIWindow *window in candidates) {
            if (!NMKWindowHasActiveContext(window)) continue;
            if (window.hidden || window.alpha <= 0.01 || window.windowLevel != UIWindowLevelNormal) continue;
            UIViewController *host = window.rootViewController;
            if (!host || !host.isViewLoaded || host.view.window != window) continue;
            [visible addObject:window];
            NMKWindowSession *existing = [self.sessions objectForKey:window];
            if (existing && existing.host == host) continue;
            if (existing) { [existing invalidate]; [self.sessions removeObjectForKey:window]; }
            NMKEvent(@"install_attempt", 0);
            NMKWindowSession *session = [[NMKWindowSession alloc] initWithWindow:window];
            NSError *error = nil;
            if ([session installData:self.configurationData featureManifestData:self.featureManifestData error:&error]) {
                [self.sessions setObject:session forKey:window]; NMKEvent(@"installed", 0);
            } else {
                [session invalidate]; NMKEvent(@"install_failed", error ? error.code : 21);
                // A malformed bundled schema cannot become valid after a retry.
                if (([error.domain isEqualToString:NMKErrorDomain] && (error.code == 2 || error.code == 3)) ||
                    ([error.domain isEqualToString:NMKFeatureErrorDomain] && error.code >= 110 && error.code <= 113)) {
                    self.configurationFailed = YES; break;
                }
            }
    }
    for (UIWindow *window in [[self.sessions keyEnumerator] allObjects]) {
        if (![visible containsObject:window]) {
            [[self.sessions objectForKey:window] invalidate]; [self.sessions removeObjectForKey:window];
            NMKEvent(@"host_detached", 0);
        }
    }
}
@end

// Deliberately retained for the loaded module's process lifetime. It owns public
// notification tokens and weak window keys, not the app's windows/controllers.
static NMKAutoLoaderManager *NMKResidentManager;

__attribute__((constructor))
static void NMKFrameworkDidLoad(void) {
    // The constructor performs no UIKit operation on the loader thread.
    dispatch_async(dispatch_get_main_queue(), ^{
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            NMKResidentManager = [[NMKAutoLoaderManager alloc] init];
            [NMKResidentManager start];
        });
    });
}
