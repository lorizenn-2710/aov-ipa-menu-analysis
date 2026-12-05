// Original NativeMenuKit source. Requires ARC, UIKit and iOS 13+.
#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

FOUNDATION_EXPORT NSString * const NMKErrorDomain;

// Runs synchronously on the main thread. value=nil means an action button.
// Return YES only after the host accepts the change. Return NO to retain state.
// Do not call back into this controller from this block. Capture the host weakly.
// Disabled items never call the handler. Text commits on editing end without
// trimming; choice values remain original zero-based option indices after search.
typedef BOOL (^NMKChangeHandler)(NSString *identifier, id _Nullable value,
                                NSError * _Nullable * _Nullable error);

@interface NMKMenuController : NSObject

// Main-thread schema validation only. Does not access preferences, install UI,
// invoke feature callbacks or apply initial values to a host.
+ (nullable NSDictionary *)validatedConfigurationFromData:(NSData *)data
                                                   error:(NSError * _Nullable * _Nullable)error;

- (nullable instancetype)initWithConfigurationData:(NSData *)data
                                    changeHandler:(NMKChangeHandler)changeHandler
                                            error:(NSError * _Nullable * _Nullable)error;
- (instancetype)init NS_UNAVAILABLE;
+ (instancetype)new NS_UNAVAILABLE;

// These APIs, including initialization and reads, must be used on the main thread.
// The host must be visible in an active UIWindowScene, or a legacy visible window
// while the app is active and has no connected scenes. Keep one controller per host.
- (BOOL)installInHostViewController:(UIViewController *)host
                            error:(NSError * _Nullable * _Nullable)error;
- (BOOL)uninstallWithError:(NSError * _Nullable * _Nullable)error;

// Validated preferences/defaults. Initial values are NOT automatically applied
// to the host; apply them explicitly before enabling the menu if needed.
// Includes disabled-item preferences; the host must not apply disabled features.
// Tab, scroll, panel and bubble positions are session UI state, not preferences.
@property (nonatomic, copy, readonly) NSDictionary<NSString *, id> *currentValues;

@end

NS_ASSUME_NONNULL_END
