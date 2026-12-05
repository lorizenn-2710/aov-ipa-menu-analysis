// Original registered features. Replace this file, not NMKAutoLoader.m, to add
// application-owned functionality. Compile exactly one registry factory source.
#import "NMKFeatureRegistry.h"
#import <CoreFoundation/CoreFoundation.h>
#import <math.h>

static BOOL NMKDFail(NSError **error, NSString *message) {
    if (error) *error = [NSError errorWithDomain:NMKFeatureErrorDomain code:120
                                      userInfo:@{NSLocalizedDescriptionKey:message}];
    return NO;
}
static BOOL NMKDNumber(id value, double lo, double hi) {
    return [value isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)value) != CFBooleanGetTypeID() &&
        isfinite([value doubleValue]) && [value doubleValue] >= lo && [value doubleValue] <= hi;
}
static BOOL NMKDChoice(id value, NSUInteger count) {
    return NMKDNumber(value, 0, count - 1) && !CFNumberIsFloatType((__bridge CFNumberRef)value);
}

@interface NMKFeatureGridView : UIView
@property (nonatomic) CGFloat spacing;
@end
@implementation NMKFeatureGridView
- (void)drawRect:(CGRect)rect {
    (void)rect;
    CGContextRef context = UIGraphicsGetCurrentContext(); if (!context) return;
    CGFloat spacing = MAX(8, MIN(96, self.spacing));
    CGContextSetStrokeColorWithColor(context, UIColor.systemYellowColor.CGColor); CGContextSetLineWidth(context, 1);
    for (NSUInteger i = 0; i < 4096 && i * spacing <= self.bounds.size.width; i++) {
        CGFloat x = i * spacing; CGContextMoveToPoint(context, x, 0); CGContextAddLineToPoint(context, x, self.bounds.size.height);
    }
    for (NSUInteger i = 0; i < 4096 && i * spacing <= self.bounds.size.height; i++) {
        CGFloat y = i * spacing; CGContextMoveToPoint(context, 0, y); CGContextAddLineToPoint(context, self.bounds.size.width, y);
    }
    CGContextStrokePath(context);
}
@end

@interface NMKDemoFeatureState : NSObject
@property (nonatomic, weak) NMKFeatureContext *context;
@property (nonatomic, strong) NMKFeatureGridView *grid;
@property (nonatomic, strong) UILabel *note;
@property (nonatomic, strong) UILabel *counterLabel;
@property (nonatomic) NSUInteger counter;
@property (nonatomic) UIUserInterfaceStyle originalStyle;
@property (nonatomic) UIUserInterfaceStyle lastStyle;
@property (nonatomic) BOOL changedStyle;
- (BOOL)attach:(NMKFeatureContext *)context error:(NSError **)error;
- (void)updateCounter;
- (void)restoreOwnedStyle;
@end
@implementation NMKDemoFeatureState
- (BOOL)attach:(NMKFeatureContext *)context error:(NSError **)error {
    self.context = context; self.originalStyle = context.host.overrideUserInterfaceStyle;
    self.grid = [[NMKFeatureGridView alloc] initWithFrame:context.host.view.bounds];
    self.grid.spacing = 32; self.grid.alpha = 0.25; self.grid.hidden = YES; self.grid.opaque = NO;
    self.grid.backgroundColor = UIColor.clearColor; self.grid.userInteractionEnabled = NO;
    self.grid.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.grid.contentMode = UIViewContentModeRedraw;
    if (![context attachOwnedView:self.grid error:error]) return NO;
    self.note = [[UILabel alloc] init]; self.note.numberOfLines = 3; self.note.text = @"Native feature note"; self.note.hidden = YES;
    self.note.font = [UIFont systemFontOfSize:16]; self.note.textColor = UIColor.labelColor;
    self.counterLabel = [[UILabel alloc] init]; self.counterLabel.numberOfLines = 1; self.counterLabel.hidden = YES;
    self.counterLabel.font = [UIFont monospacedDigitSystemFontOfSize:18 weight:UIFontWeightMedium];
    self.counterLabel.textColor = UIColor.labelColor;
    for (UILabel *label in @[self.note, self.counterLabel]) {
        label.backgroundColor = [UIColor.secondarySystemBackgroundColor colorWithAlphaComponent:0.9];
        label.layer.cornerRadius = 8; label.clipsToBounds = YES; label.translatesAutoresizingMaskIntoConstraints = NO;
        if (![context attachOwnedView:label error:error]) return NO;
    }
    UILayoutGuide *safe = context.ownedContainer.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [self.counterLabel.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [self.counterLabel.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [self.counterLabel.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor constant:-16],
        [self.counterLabel.heightAnchor constraintEqualToConstant:38],
        [self.note.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [self.note.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [self.note.bottomAnchor constraintEqualToAnchor:self.counterLabel.topAnchor constant:-8],
        [self.note.heightAnchor constraintEqualToConstant:90]
    ]];
    [self updateCounter];
    NMKDemoFeatureState *state = self;
    return [context addCleanup:^{ [state restoreOwnedStyle]; } error:error];
}
- (void)updateCounter { self.counterLabel.text = [NSString stringWithFormat:@"Module counter: %lu", (unsigned long)self.counter]; }
- (void)restoreOwnedStyle {
    UIViewController *host = self.context.host;
    if (host && self.changedStyle && host.overrideUserInterfaceStyle == self.lastStyle) host.overrideUserInterfaceStyle = self.originalStyle;
    self.changedStyle = NO;
}
@end

NMKFeatureRegistry *NMKCreateFeatureRegistry(NMKFeatureContext *context, NSError **error) {
    if (!NSThread.isMainThread || !context.isValid) { NMKDFail(error, @"Feature factory requires a valid main-thread context."); return nil; }
    NMKFeatureRegistry *registry = [[NMKFeatureRegistry alloc] initWithContext:context];
    NMKDemoFeatureState *state = [[NMKDemoFeatureState alloc] init];
    if (![state attach:context error:error]) return nil;
    NSArray<NSDictionary *> *definitions = @[
        @{@"id":@"gridVisible", @"type":@"toggle", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; (void)e; state.grid.hidden = ![v boolValue]; return YES;
        } copy]},
        @{@"id":@"gridOpacity", @"type":@"slider", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; if (!NMKDNumber(v, 0.05, 0.8)) return NMKDFail(e, @"Grid opacity must be between 0.05 and 0.8.");
            state.grid.alpha = [v doubleValue]; return YES;
        } copy]},
        @{@"id":@"gridSpacing", @"type":@"slider", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; if (!NMKDNumber(v, 8, 96)) return NMKDFail(e, @"Grid spacing must be between 8 and 96 points.");
            state.grid.spacing = [v doubleValue]; [state.grid setNeedsDisplay]; return YES;
        } copy]},
        @{@"id":@"theme", @"type":@"choice", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            if (!NMKDChoice(v, 3)) return NMKDFail(e, @"Theme requires host/light/dark choices.");
            NSInteger selected = [v integerValue]; UIUserInterfaceStyle style = selected == 1 ? UIUserInterfaceStyleLight : selected == 2 ? UIUserInterfaceStyleDark : state.originalStyle;
            c.host.overrideUserInterfaceStyle = style; state.lastStyle = style; state.changedStyle = YES; return YES;
        } copy]},
        @{@"id":@"noteText", @"type":@"text", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; if (![v isKindOfClass:NSString.class] || [v length] > 160) return NMKDFail(e, @"Note text is limited to 160 UTF-16 units.");
            state.note.text = v; return YES;
        } copy]},
        @{@"id":@"noteVisible", @"type":@"toggle", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; (void)e; state.note.hidden = ![v boolValue]; return YES;
        } copy]},
        @{@"id":@"noteTextSize", @"type":@"slider", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; if (!NMKDNumber(v, 12, 32)) return NMKDFail(e, @"Note text size must be between 12 and 32.");
            state.note.font = [UIFont systemFontOfSize:[v doubleValue]]; return YES;
        } copy]},
        @{@"id":@"noteColor", @"type":@"choice", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; if (!NMKDChoice(v, 4)) return NMKDFail(e, @"Note color requires the four provided choices.");
            state.note.textColor = @[UIColor.labelColor, UIColor.systemBlueColor, UIColor.systemGreenColor, UIColor.systemOrangeColor][[v unsignedIntegerValue]]; return YES;
        } copy]},
        @{@"id":@"counterVisible", @"type":@"toggle", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; (void)e; state.counterLabel.hidden = ![v boolValue]; return YES;
        } copy]},
        @{@"id":@"counterIncrement", @"type":@"action", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; (void)v; if (state.counter >= 1000000) return NMKDFail(e, @"The demonstration counter reached its limit.");
            state.counter++; [state updateCounter]; return YES;
        } copy]},
        @{@"id":@"counterReset", @"type":@"action", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)c; (void)v; (void)e; state.counter = 0; [state updateCounter]; return YES;
        } copy]},
        @{@"id":@"showModuleInfo", @"type":@"action", @"handler":[^BOOL(NMKFeatureContext *c, id v, NSError **e) {
            (void)v; UIViewController *host = c.host;
            if (host.presentedViewController || host.isBeingDismissed) return NMKDFail(e, @"Close the current dialog first.");
            UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"NativeMenuKit features"
                message:@"Twelve typed, registered features control module-owned views and UIKit appearance. The counter is local to this session. No gameplay or authentication logic is modified."
                preferredStyle:UIAlertControllerStyleAlert];
            [alert addAction:[UIAlertAction actionWithTitle:@"OK" style:UIAlertActionStyleDefault handler:nil]];
            [host presentViewController:alert animated:YES completion:nil]; return YES;
        } copy]}
    ];
    for (NSDictionary *definition in definitions) if (![registry registerIdentifier:definition[@"id"] type:definition[@"type"]
        handler:definition[@"handler"] error:error]) return nil;
    return registry;
}
