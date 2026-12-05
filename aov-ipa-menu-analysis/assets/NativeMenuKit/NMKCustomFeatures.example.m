// A different feature set with different IDs. Build with the paired custom
// manifest/config; no edit to NMKAutoLoader.m is needed.
#import "NMKFeatureRegistry.h"

@interface NMKCustomBadgeState : NSObject
@property (nonatomic, weak) NMKFeatureContext *context;
@property (nonatomic, strong) UILabel *label;
@property (nonatomic, copy) NSString *text;
@property (nonatomic) NSUInteger count;
- (void)refresh;
@end
@implementation NMKCustomBadgeState
- (void)refresh { self.label.text = [NSString stringWithFormat:@"%@ · %lu", self.text, (unsigned long)self.count]; }
@end

NMKFeatureRegistry *NMKCreateFeatureRegistry(NMKFeatureContext *context, NSError **error) {
    if (!NSThread.isMainThread || !context.isValid) {
        if (error) *error = [NSError errorWithDomain:NMKFeatureErrorDomain code:130 userInfo:@{NSLocalizedDescriptionKey:@"Custom features require the main thread."}];
        return nil;
    }
    NMKFeatureRegistry *registry = [[NMKFeatureRegistry alloc] initWithContext:context];
    NMKCustomBadgeState *state = [[NMKCustomBadgeState alloc] init]; state.context = context; state.text = @"My badge";
    state.label = [[UILabel alloc] init]; state.label.numberOfLines = 2; state.label.hidden = YES;
    state.label.font = [UIFont systemFontOfSize:22 weight:UIFontWeightSemibold];
    state.label.textColor = UIColor.whiteColor; state.label.backgroundColor = UIColor.systemIndigoColor;
    state.label.layer.cornerRadius = 12; state.label.clipsToBounds = YES;
    state.label.textAlignment = NSTextAlignmentCenter; state.label.translatesAutoresizingMaskIntoConstraints = NO;
    if (![context attachOwnedView:state.label error:error]) return nil;
    UILayoutGuide *safe = context.ownedContainer.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [state.label.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:20],
        [state.label.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-20],
        [state.label.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor constant:-28],
        [state.label.heightAnchor constraintEqualToConstant:80]
    ]];
    [state refresh];
    if (![registry registerIdentifier:@"badgeText" type:@"text" handler:^BOOL(NMKFeatureContext *c, id v, NSError **e) {
        (void)c;
        if (![v isKindOfClass:NSString.class] || [v length] > 80) {
            if (e) *e = [NSError errorWithDomain:NMKFeatureErrorDomain code:131 userInfo:@{NSLocalizedDescriptionKey:@"Badge text is limited to 80 UTF-16 units."}];
            return NO;
        }
        state.text = v; [state refresh]; return YES;
    } error:error]) return nil;
    if (![registry registerIdentifier:@"badgeVisible" type:@"toggle" handler:^BOOL(NMKFeatureContext *c, id v, NSError **e) {
        (void)c; (void)e; state.label.hidden = ![v boolValue]; return YES;
    } error:error]) return nil;
    if (![registry registerIdentifier:@"badgeIncrement" type:@"action" handler:^BOOL(NMKFeatureContext *c, id v, NSError **e) {
        (void)c; (void)v;
        if (state.count >= 1000000) {
            if (e) *e = [NSError errorWithDomain:NMKFeatureErrorDomain code:132 userInfo:@{NSLocalizedDescriptionKey:@"Badge counter reached its limit."}]; return NO;
        }
        state.count++; [state refresh]; return YES;
    } error:error]) return nil;
    if (![registry registerIdentifier:@"badgeReset" type:@"action" handler:^BOOL(NMKFeatureContext *c, id v, NSError **e) {
        (void)c; (void)v; (void)e; state.count = 0; [state refresh]; return YES;
    } error:error]) return nil;
    return registry;
}
