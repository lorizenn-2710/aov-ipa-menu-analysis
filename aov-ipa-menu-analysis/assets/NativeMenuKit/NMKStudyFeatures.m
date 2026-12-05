// Original module-owned UI features for a reproducible menu integration study.
// Compile only this feature factory, not the default/custom example factories.
#import "NMKFeatureRegistry.h"

@interface NMKStudyState : NSObject
@property (nonatomic, strong) UILabel *label;
@property (nonatomic, copy) NSString *caption;
@property (nonatomic) NSUInteger count;
- (void)refresh;
@end

@implementation NMKStudyState
- (void)refresh {
    self.label.text = [NSString stringWithFormat:@"%@ · %lu", self.caption,
                       (unsigned long)self.count];
}
@end

NMKFeatureRegistry *NMKCreateFeatureRegistry(NMKFeatureContext *context, NSError **error) {
    if (!NSThread.isMainThread || !context.isValid) {
        if (error) *error = [NSError errorWithDomain:NMKFeatureErrorDomain code:210
            userInfo:@{NSLocalizedDescriptionKey:@"Study features require an active main-thread context."}];
        return nil;
    }
    NMKFeatureRegistry *registry = [[NMKFeatureRegistry alloc] initWithContext:context];
    NMKStudyState *state = [[NMKStudyState alloc] init];
    state.caption = @"Menu nghiên cứu";
    state.label = [[UILabel alloc] init];
    state.label.hidden = YES;
    state.label.numberOfLines = 2;
    state.label.textAlignment = NSTextAlignmentCenter;
    state.label.textColor = UIColor.whiteColor;
    state.label.backgroundColor = UIColor.systemIndigoColor;
    state.label.font = [UIFont systemFontOfSize:17 weight:UIFontWeightSemibold];
    state.label.layer.cornerRadius = 12;
    state.label.clipsToBounds = YES;
    state.label.translatesAutoresizingMaskIntoConstraints = NO;
    if (![context attachOwnedView:state.label error:error]) return nil;
    UILayoutGuide *safe = context.ownedContainer.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [state.label.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:20],
        [state.label.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-20],
        [state.label.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor constant:-20],
        [state.label.heightAnchor constraintEqualToConstant:70]
    ]];
    [state refresh];
    if (![registry registerIdentifier:@"studyCaption" type:@"text"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c;
            if (![value isKindOfClass:NSString.class] || [value length] > 80) {
                if (e) *e = [NSError errorWithDomain:NMKFeatureErrorDomain code:211
                    userInfo:@{NSLocalizedDescriptionKey:@"Caption exceeds 80 UTF-16 units."}];
                return NO;
            }
            state.caption = value; [state refresh]; return YES;
        } error:error]) return nil;
    if (![registry registerIdentifier:@"studyVisible" type:@"toggle"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c; (void)e; state.label.hidden = ![value boolValue]; return YES;
        } error:error]) return nil;
    if (![registry registerIdentifier:@"studyOpacity" type:@"slider"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c;
            double alpha = [value doubleValue];
            if (!(alpha >= 0.2 && alpha <= 1.0)) {
                if (e) *e = [NSError errorWithDomain:NMKFeatureErrorDomain code:212
                    userInfo:@{NSLocalizedDescriptionKey:@"Opacity must be between 0.2 and 1.0."}];
                return NO;
            }
            state.label.alpha = alpha; return YES;
        } error:error]) return nil;
    if (![registry registerIdentifier:@"studyIncrement" type:@"action"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c; (void)value;
            if (state.count >= 1000000) {
                if (e) *e = [NSError errorWithDomain:NMKFeatureErrorDomain code:213
                    userInfo:@{NSLocalizedDescriptionKey:@"Counter reached its limit."}];
                return NO;
            }
            state.count++; [state refresh]; return YES;
        } error:error]) return nil;
    if (![registry registerIdentifier:@"studyReset" type:@"action"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c; (void)value; (void)e;
            state.count = 0; [state refresh]; return YES;
        } error:error]) return nil;
    return registry;
}
