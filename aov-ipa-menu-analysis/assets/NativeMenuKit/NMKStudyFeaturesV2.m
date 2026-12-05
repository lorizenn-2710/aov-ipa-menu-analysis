// Original module-owned UI features for a reproducible menu integration study.
// Compile only this feature factory, not the default/custom example factories.
#import "NMKFeatureRegistry.h"

@interface NMKStudyV2State : NSObject
@property (nonatomic, strong) UILabel *label;
@property (nonatomic, copy) NSString *caption;
@property (nonatomic) NSUInteger count;
@property (nonatomic) BOOL elapsedVisible;
@property (nonatomic) NSTimeInterval startedAt;
@property (nonatomic, strong) NSTimer *timer;
- (void)stopTimer;
- (void)startTimer;
- (void)refresh;
@end

@implementation NMKStudyV2State
- (void)refresh {
    NSString *elapsed = self.elapsedVisible
        ? [NSString stringWithFormat:@"\nPhiên menu: %.0f giây",
           MAX(0.0, NSProcessInfo.processInfo.systemUptime - self.startedAt)] : @"";
    self.label.text = [NSString stringWithFormat:@"%@ · %lu%@", self.caption,
                       (unsigned long)self.count, elapsed];
}
- (void)stopTimer {
    [self.timer invalidate]; self.timer = nil;
}
- (void)startTimer {
    [self stopTimer];
    __weak typeof(self) weakSelf = self;
    self.timer = [NSTimer scheduledTimerWithTimeInterval:1.0 repeats:YES block:^(NSTimer *timer) {
        NMKStudyV2State *state = weakSelf;
        if (!state) { [timer invalidate]; return; }
        if (UIApplication.sharedApplication.applicationState == UIApplicationStateActive &&
            state.label.window && !state.label.hidden) [state refresh];
    }];
    self.timer.tolerance = 0.2;
}
@end

NMKFeatureRegistry *NMKCreateFeatureRegistry(NMKFeatureContext *context, NSError **error) {
    if (!NSThread.isMainThread || !context.isValid) {
        if (error) *error = [NSError errorWithDomain:NMKFeatureErrorDomain code:210
            userInfo:@{NSLocalizedDescriptionKey:@"Study features require an active main-thread context."}];
        return nil;
    }
    NMKFeatureRegistry *registry = [[NMKFeatureRegistry alloc] initWithContext:context];
    NMKStudyV2State *state = [[NMKStudyV2State alloc] init];
    state.caption = @"Menu nghiên cứu";
    state.startedAt = NSProcessInfo.processInfo.systemUptime;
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
    if (![context addCleanup:^{ [state stopTimer]; } error:error]) return nil;
    if (![registry registerIdentifier:@"studyFontSize" type:@"slider"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c;
            double size = [value doubleValue];
            if (!(size >= 12 && size <= 24)) {
                if (e) *e = [NSError errorWithDomain:NMKFeatureErrorDomain code:214
                    userInfo:@{NSLocalizedDescriptionKey:@"Font size must be between 12 and 24."}];
                return NO;
            }
            state.label.font = [UIFont systemFontOfSize:size weight:UIFontWeightSemibold];
            return YES;
        } error:error]) return nil;
    if (![registry registerIdentifier:@"studyPalette" type:@"choice"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c;
            NSArray<UIColor *> *colors = @[UIColor.systemIndigoColor, UIColor.systemTealColor,
                                          UIColor.darkGrayColor];
            NSInteger index = [value integerValue];
            if (index < 0 || (NSUInteger)index >= colors.count) {
                if (e) *e = [NSError errorWithDomain:NMKFeatureErrorDomain code:215
                    userInfo:@{NSLocalizedDescriptionKey:@"Unknown palette."}];
                return NO;
            }
            state.label.backgroundColor = colors[(NSUInteger)index]; return YES;
        } error:error]) return nil;
    if (![registry registerIdentifier:@"studyElapsed" type:@"toggle"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c; (void)e;
            state.elapsedVisible = [value boolValue];
            if (state.elapsedVisible) [state startTimer]; else [state stopTimer];
            [state refresh]; return YES;
        } error:error]) return nil;
    return registry;
}
