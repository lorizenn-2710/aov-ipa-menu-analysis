#import "NMKMenuController.h"

NS_ASSUME_NONNULL_BEGIN

FOUNDATION_EXPORT NSString * const NMKFeatureErrorDomain;

// All context/registry APIs run on the main thread. The context never owns the
// application's host/controller. Feature views belong to a noninteractive
// container inserted before the menu; they do not replace the host's UI.
@interface NMKFeatureContext : NSObject
- (instancetype)initWithHost:(UIViewController *)host;
@property (nonatomic, weak, readonly, nullable) UIViewController *host;
@property (nonatomic, weak, nullable) NMKMenuController *menu;
@property (nonatomic, readonly, getter=isValid) BOOL valid;
@property (nonatomic, strong, readonly, nullable) UIView *ownedContainer;
- (BOOL)attachOwnedView:(UIView *)view error:(NSError * _Nullable * _Nullable)error;
// Cleanup runs in reverse registration order before owned views are removed.
// A cleanup block may retain feature state; feature state must hold context weakly.
- (BOOL)addCleanup:(dispatch_block_t)cleanup error:(NSError * _Nullable * _Nullable)error;
- (void)invalidate;
@end

typedef BOOL (^NMKRegisteredFeatureHandler)(NMKFeatureContext *context,
    id _Nullable value, NSError * _Nullable * _Nullable error);

@interface NMKFeatureRegistry : NSObject
- (instancetype)initWithContext:(NMKFeatureContext *)context;
- (BOOL)registerIdentifier:(NSString *)identifier type:(NSString *)type
                   handler:(NMKRegisteredFeatureHandler)handler
                     error:(NSError * _Nullable * _Nullable)error;
// Configuration is revalidated by NMKMenuController's side-effect-free parser.
// Manifest must describe the actual registry exactly. Enabled menu items may use
// a subset; disabled items need no adapter and never enter the allowed callback set.
- (BOOL)validateMenuConfiguration:(NSDictionary *)configuration
             featureManifestData:(NSData *)manifestData
                           error:(NSError * _Nullable * _Nullable)error;
- (BOOL)restoreValues:(NSDictionary<NSString *, id> *)values
        configuration:(NSDictionary *)configuration
                error:(NSError * _Nullable * _Nullable)error;
- (BOOL)applyIdentifier:(NSString *)identifier value:(nullable id)value
                  error:(NSError * _Nullable * _Nullable)error;
@property (nonatomic, copy, readonly) NSDictionary<NSString *, NSString *> *registeredTypes;
@end

// Compile exactly one implementation of this symbol into the framework:
// NMKDemoFeatures.m or a custom features source. The generic loader is unchanged.
FOUNDATION_EXPORT NMKFeatureRegistry * _Nullable NMKCreateFeatureRegistry(
    NMKFeatureContext *context, NSError * _Nullable * _Nullable error);

NS_ASSUME_NONNULL_END
