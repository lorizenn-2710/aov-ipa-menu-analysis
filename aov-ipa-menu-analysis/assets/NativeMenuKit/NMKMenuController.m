// Original source, independent of the analyzed IPA binaries.
#import "NMKMenuController.h"
#import <CoreFoundation/CoreFoundation.h>
#import <math.h>
#import <float.h>

NSString * const NMKErrorDomain = @"NativeMenuKit";

static BOOL NMKFail(NSError **error, NSInteger code, NSString *message) {
    if (error) *error = [NSError errorWithDomain:NMKErrorDomain code:code
                                      userInfo:@{NSLocalizedDescriptionKey: message}];
    return NO;
}

static BOOL NMKMain(NSError **error) {
    return [NSThread isMainThread] || NMKFail(error, 1, @"Use NativeMenuKit on the main thread.");
}

static BOOL NMKBool(id v) {
    return [v isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)v) == CFBooleanGetTypeID();
}

static BOOL NMKNumber(id v) {
    return [v isKindOfClass:NSNumber.class] && !NMKBool(v) && isfinite([v doubleValue]);
}

static BOOL NMKInteger(id v) {
    return NMKNumber(v) && !CFNumberIsFloatType((__bridge CFNumberRef)v);
}

static BOOL NMKText(id v) {
    return [v isKindOfClass:NSString.class] && [v length] > 0 && [v length] <= 100 &&
        [[v stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet] length] > 0;
}

static BOOL NMKSingleLine(id value, NSUInteger maximum) {
    if (![value isKindOfClass:NSString.class] || [value length] > maximum) return NO;
    for (NSUInteger i = 0; i < [value length]; i++) {
        unichar c = [value characterAtIndex:i];
        if (c < 0x20 || (c >= 0x7f && c <= 0x9f) || c == 0x2028 || c == 0x2029) return NO;
    }
    return YES;
}

static BOOL NMKEnabled(NSDictionary *item) {
    return item[@"enabled"] == nil || [item[@"enabled"] boolValue];
}

static BOOL NMKIdentifier(id v, NSUInteger min, NSUInteger max) {
    if (![v isKindOfClass:NSString.class] || [v length] < min || [v length] > max) return NO;
    unichar first = [v characterAtIndex:0];
    if (!((first >= 'A' && first <= 'Z') || (first >= 'a' && first <= 'z'))) return NO;
    NSCharacterSet *allowed = [NSCharacterSet characterSetWithCharactersInString:
        @"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-"];
    return [v rangeOfCharacterFromSet:allowed.invertedSet].location == NSNotFound;
}

static BOOL NMKKeys(NSDictionary *d, NSArray *allowed) {
    return [d isKindOfClass:NSDictionary.class] &&
        [[NSSet setWithArray:d.allKeys] isSubsetOfSet:[NSSet setWithArray:allowed]];
}

static BOOL NMKAppearance(id appearance) {
    if (!appearance) return YES;
    if (!NMKKeys(appearance, @[@"style", @"accent_color", @"panel_width", @"panel_height", @"font_size", @"bubble_size"])) return NO;
    id style = appearance[@"style"], color = appearance[@"accent_color"];
    if (style && ![style isEqual:@"system"] && ![style isEqual:@"compact-dark"] && ![style isEqual:@"primary-study"]) return NO;
    if ([style isEqual:@"primary-study"] && (appearance[@"panel_width"] || appearance[@"panel_height"])) return NO;
    if (color) {
        if (![color isKindOfClass:NSString.class] || [color length] != 7 || ![color hasPrefix:@"#"]) return NO;
        NSCharacterSet *hex = [NSCharacterSet characterSetWithCharactersInString:@"0123456789ABCDEFabcdef"];
        if ([[color substringFromIndex:1] rangeOfCharacterFromSet:hex.invertedSet].location != NSNotFound) return NO;
    }
    NSDictionary *ranges = @{@"panel_width": @[@260, @600], @"panel_height": @[@240, @800],
                             @"font_size": @[@12, @24], @"bubble_size": @[@40, @80]};
    for (NSString *key in ranges) {
        id value = appearance[key]; NSArray *range = ranges[key];
        if (value && (!NMKNumber(value) || [value doubleValue] < [range[0] doubleValue] ||
                      [value doubleValue] > [range[1] doubleValue])) return NO;
    }
    return YES;
}

// NSJSONSerialization otherwise silently keeps one value for duplicate keys.
// This lexical precheck detects equivalent escaped keys too. The system parser
// still validates all JSON grammar; this function is not a replacement parser.
static BOOL NMKUniqueJSONKeys(NSData *data, NSError **error) {
    if (![data isKindOfClass:NSData.class] || data.length > 1024 * 1024) return NMKFail(error, 2, @"Config must be data of at most 1 MiB.");
    NSString *s = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    if (!s) return NMKFail(error, 2, @"Config must be UTF-8 JSON.");
    NSMutableArray *stack = [NSMutableArray array];
    for (NSUInteger i = 0; i < s.length; i++) {
        unichar c = [s characterAtIndex:i];
        if (c == '"') {
            NSUInteger start = i;
            BOOL closed = NO;
            while (++i < s.length) {
                unichar t = [s characterAtIndex:i];
                if (t == '\\') { i++; continue; }
                if (t == '"') { closed = YES; break; }
            }
            if (!closed) return NMKFail(error, 2, @"Unterminated JSON string.");
            id top = stack.lastObject;
            if ([top isKindOfClass:NSMutableDictionary.class] && [top[@"key"] boolValue]) {
                NSString *literal = [s substringWithRange:NSMakeRange(start, i - start + 1)];
                NSData *keyData = [[NSString stringWithFormat:@"[%@]", literal] dataUsingEncoding:NSUTF8StringEncoding];
                NSArray *decoded = [NSJSONSerialization JSONObjectWithData:keyData options:0 error:nil];
                NSString *key = decoded.firstObject;
                if (![key isKindOfClass:NSString.class]) return NMKFail(error, 2, @"Invalid JSON key.");
                NSMutableSet *keys = top[@"keys"];
                if ([keys containsObject:key]) return NMKFail(error, 2, @"Duplicate JSON object key.");
                [keys addObject:key]; top[@"key"] = @NO;
            }
        } else if (c == '{' || c == '[') {
            if (stack.count >= 32) return NMKFail(error, 2, @"Config nesting exceeds 32 levels.");
            [stack addObject:c == '{' ? [@{@"key": @YES, @"keys": [NSMutableSet set]} mutableCopy] : NSNull.null];
        } else if (c == '}' || c == ']') {
            if (!stack.count) return NMKFail(error, 2, @"Invalid JSON nesting.");
            [stack removeLastObject];
        } else if (c == ',' && [stack.lastObject isKindOfClass:NSMutableDictionary.class]) {
            stack.lastObject[@"key"] = @YES;
        }
    }
    return YES;
}

static NSDictionary *NMKParse(NSData *data, NSError **error) {
    if (!NMKUniqueJSONKeys(data, error)) return nil;
    id root = [NSJSONSerialization JSONObjectWithData:data options:0 error:error];
    if (!NMKKeys(root, @[@"schema_version", @"namespace", @"title", @"tabs", @"appearance"]) ||
        !NMKInteger(root[@"schema_version"]) || [root[@"schema_version"] doubleValue] != 1 ||
        !NMKIdentifier(root[@"namespace"], 3, 128) || [root[@"namespace"] rangeOfString:@"."].location == NSNotFound ||
        !NMKText(root[@"title"]) || ![root[@"tabs"] isKindOfClass:NSArray.class] ||
        [root[@"tabs"] count] < 1 || [root[@"tabs"] count] > 8 || !NMKAppearance(root[@"appearance"])) {
        NMKFail(error, 3, @"Invalid menu root/schema/namespace/title/tabs."); return nil;
    }
    NSMutableSet *tabIDs = [NSMutableSet set], *itemIDs = [NSMutableSet set];
    NSUInteger total = 0;
    for (id tab in root[@"tabs"]) {
        if (!NMKKeys(tab, @[@"id", @"title", @"items"]) || !NMKIdentifier(tab[@"id"], 1, 64) ||
            !NMKText(tab[@"title"]) || [tabIDs containsObject:tab[@"id"]] ||
            ![tab[@"items"] isKindOfClass:NSArray.class] || [tab[@"items"] count] < 1 || [tab[@"items"] count] > 40) {
            NMKFail(error, 3, @"Invalid or duplicate tab."); return nil;
        }
        [tabIDs addObject:tab[@"id"]];
        for (id item in tab[@"items"]) {
            if (++total > 128 || ![item isKindOfClass:NSDictionary.class] ||
                !NMKIdentifier(item[@"id"], 1, 64) || !NMKText(item[@"title"]) ||
                [itemIDs containsObject:item[@"id"]] || ![item[@"type"] isKindOfClass:NSString.class]) {
                NMKFail(error, 3, @"Invalid item or duplicate item ID."); return nil;
            }
            NSString *type = item[@"type"];
            NSArray *keys = @[@"id", @"title", @"type", @"default"];
            id enabled = item[@"enabled"], reason = item[@"disabled_reason"];
            if ((enabled && !NMKBool(enabled)) ||
                (reason && (NMKEnabled(item) || ![reason isKindOfClass:NSString.class] || [reason length] > 160 ||
                            ![[reason stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet] length]))) {
                NMKFail(error, 3, @"Invalid enabled state or disabled reason."); return nil;
            }
            BOOL valid = NO;
            if ([type isEqualToString:@"toggle"]) valid = NMKBool(item[@"default"]);
            else if ([type isEqualToString:@"slider"]) {
                keys = @[@"id", @"title", @"type", @"default", @"min", @"max"];
                double lo = [item[@"min"] respondsToSelector:@selector(doubleValue)] ? [item[@"min"] doubleValue] : NAN;
                double hi = [item[@"max"] respondsToSelector:@selector(doubleValue)] ? [item[@"max"] doubleValue] : NAN;
                double d = [item[@"default"] respondsToSelector:@selector(doubleValue)] ? [item[@"default"] doubleValue] : NAN;
                valid = NMKNumber(item[@"min"]) && NMKNumber(item[@"max"]) && NMKNumber(item[@"default"]) &&
                    lo < hi && d >= lo && d <= hi && fabs(lo) <= FLT_MAX && fabs(hi) <= FLT_MAX &&
                    (float)lo < (float)hi;
            } else if ([type isEqualToString:@"choice"]) {
                keys = @[@"id", @"title", @"type", @"default", @"options"];
                id options = item[@"options"], d = item[@"default"];
                valid = [options isKindOfClass:NSArray.class] && [options count] >= 2 && [options count] <= 256 &&
                    NMKInteger(d) && [d doubleValue] >= 0 && [d doubleValue] < [options count];
                if (valid) {
                    NSMutableSet *unique = [NSMutableSet set];
                    for (id option in options) {
                        if (!NMKText(option) || [unique containsObject:option]) { valid = NO; break; }
                        [unique addObject:option];
                    }
                }
            } else if ([type isEqualToString:@"text"]) {
                keys = @[@"id", @"title", @"type", @"default", @"max_length"];
                id maximum = item[@"max_length"];
                valid = NMKInteger(maximum) && [maximum doubleValue] >= 1 && [maximum doubleValue] <= 256 &&
                    NMKSingleLine(item[@"default"], [maximum unsignedIntegerValue]);
            } else if ([type isEqualToString:@"action"]) {
                keys = @[@"id", @"title", @"type"]; valid = YES;
            }
            keys = [keys arrayByAddingObjectsFromArray:@[@"enabled", @"disabled_reason"]];
            if (!valid || !NMKKeys(item, keys)) { NMKFail(error, 3, @"Invalid item type, fields or default/range/options."); return nil; }
            [itemIDs addObject:item[@"id"]];
        }
    }
    return root;
}

static BOOL NMKValidValue(NSDictionary *item, id v) {
    NSString *type = item[@"type"];
    if ([type isEqualToString:@"toggle"]) return NMKBool(v);
    if ([type isEqualToString:@"slider"]) return NMKNumber(v) && [v doubleValue] >= [item[@"min"] doubleValue] && [v doubleValue] <= [item[@"max"] doubleValue];
    if ([type isEqualToString:@"choice"]) return NMKInteger(v) && [v doubleValue] >= 0 && [v doubleValue] < [item[@"options"] count];
    if ([type isEqualToString:@"text"]) return NMKSingleLine(v, [item[@"max_length"] unsignedIntegerValue]);
    return NO;
}

@interface NMKOverlayView : UIView
@property (nonatomic, copy) void (^onLayout)(void);
@end
@implementation NMKOverlayView
- (UIView *)hitTest:(CGPoint)p withEvent:(UIEvent *)event {
    UIView *hit = [super hitTest:p withEvent:event];
    return hit == self ? nil : hit; // The rest of the host remains interactive.
}
- (void)layoutSubviews { [super layoutSubviews]; if (self.onLayout) self.onLayout(); }
- (void)safeAreaInsetsDidChange { [super safeAreaInsetsDidChange]; [self setNeedsLayout]; }
@end

@interface NMKChoicePickerController : UITableViewController <UISearchResultsUpdating>
@property (nonatomic, copy) NSArray<NSString *> *options;
@property (nonatomic, copy) NSArray<NSNumber *> *filteredIndices;
@property (nonatomic) NSUInteger selectedIndex;
@property (nonatomic, strong) UISearchController *search;
@property (nonatomic, strong) UIFont *optionFont;
@property (nonatomic, copy) void (^onSelection)(NSUInteger);
@property (nonatomic, copy) void (^onCancel)(void);
- (void)prepareForDismissal;
@end

@implementation NMKChoicePickerController
- (void)viewDidLoad {
    [super viewDidLoad];
    self.tableView.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    self.search = [[UISearchController alloc] initWithSearchResultsController:nil];
    self.search.searchResultsUpdater = self; self.search.obscuresBackgroundDuringPresentation = NO;
    self.navigationItem.searchController = self.search;
    self.navigationItem.hidesSearchBarWhenScrolling = NO; self.definesPresentationContext = YES;
    self.navigationItem.leftBarButtonItem = [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemCancel
        target:self action:@selector(cancel)];
    [self updateSearchResultsForSearchController:self.search];
}
- (void)updateSearchResultsForSearchController:(UISearchController *)searchController {
    NSString *query = searchController.searchBar.text ?: @"";
    NSMutableArray *indices = [NSMutableArray array];
    for (NSUInteger index = 0; index < self.options.count; index++) {
        if (!query.length || [self.options[index] rangeOfString:query
            options:NSCaseInsensitiveSearch | NSDiacriticInsensitiveSearch].location != NSNotFound) {
            [indices addObject:@(index)];
        }
    }
    self.filteredIndices = indices;
    [self.tableView reloadData];
    UILabel *empty = nil;
    if (!indices.count) {
        empty = [[UILabel alloc] init]; empty.text = @"No matching options";
        empty.textAlignment = NSTextAlignmentCenter; empty.textColor = UIColor.secondaryLabelColor;
    }
    self.tableView.backgroundView = empty;
}
- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    (void)tableView; (void)section; return (NSInteger)self.filteredIndices.count;
}
- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:(NSIndexPath *)indexPath {
    UITableViewCell *cell = [tableView dequeueReusableCellWithIdentifier:@"Option"];
    if (!cell) cell = [[UITableViewCell alloc] initWithStyle:UITableViewCellStyleDefault reuseIdentifier:@"Option"];
    NSUInteger index = self.filteredIndices[(NSUInteger)indexPath.row].unsignedIntegerValue;
    cell.textLabel.text = self.options[index]; cell.textLabel.numberOfLines = 0;
    cell.textLabel.font = self.optionFont; cell.textLabel.adjustsFontForContentSizeCategory = YES;
    cell.accessoryType = index == self.selectedIndex ? UITableViewCellAccessoryCheckmark : UITableViewCellAccessoryNone;
    cell.accessibilityTraits = UIAccessibilityTraitButton | (index == self.selectedIndex ? UIAccessibilityTraitSelected : 0);
    return cell;
}
- (void)tableView:(UITableView *)tableView didSelectRowAtIndexPath:(NSIndexPath *)indexPath {
    [tableView deselectRowAtIndexPath:indexPath animated:YES];
    if ((NSUInteger)indexPath.row < self.filteredIndices.count && self.onSelection) {
        self.onSelection(self.filteredIndices[(NSUInteger)indexPath.row].unsignedIntegerValue);
    }
}
- (void)cancel { if (self.onCancel) self.onCancel(); }
- (void)prepareForDismissal {
    self.onSelection = nil; self.onCancel = nil; self.search.active = NO;
}
@end

@interface NMKMenuController () <UITextFieldDelegate, UIGestureRecognizerDelegate, UIAdaptivePresentationControllerDelegate>
@property (nonatomic, copy) NSDictionary *configuration;
@property (nonatomic, copy) NSDictionary *appearance;
@property (nonatomic, copy) NMKChangeHandler changeHandler;
@property (nonatomic, copy) NSString *storageKey;
@property (nonatomic, strong) NSMutableDictionary<NSString *, id> *values;
@property (nonatomic, strong) NSDictionary<NSString *, NSDictionary *> *itemsByID;
@property (nonatomic, weak) UIViewController *host;
@property (nonatomic, strong) NMKOverlayView *overlay;
@property (nonatomic, strong) UIView *panel;
@property (nonatomic, strong) UIView *header;
@property (nonatomic, strong) UIButton *bubble;
@property (nonatomic, strong) UILabel *heading;
@property (nonatomic, strong) UIButton *closeButton;
@property (nonatomic, strong) UIScrollView *tabScroll;
@property (nonatomic, strong) UIStackView *tabStack;
@property (nonatomic, strong) UIScrollView *bodyScroll;
@property (nonatomic, strong) UIStackView *rows;
@property (nonatomic, strong) UILabel *status;
@property (nonatomic, strong) NSMutableDictionary<NSString *, UIControl *> *controls;
@property (nonatomic, strong) NSMutableDictionary<NSString *, UILabel *> *valueLabels;
@property (nonatomic, strong) NSMutableDictionary<NSString *, NSValue *> *tabOffsets;
@property (nonatomic, strong) UINavigationController *choiceNavigation;
@property (nonatomic) NSUInteger selectedTab;
@property (nonatomic) BOOL handlingChange;
@property (nonatomic) BOOL placedBubble;
@property (nonatomic) BOOL placedPanel;
@property (nonatomic) CGPoint panelCenter;
@property (nonatomic) CGRect keyboardScreenFrame;
@property (nonatomic) BOOL keyboardVisible;
@end

@implementation NMKMenuController
+ (NSDictionary *)validatedConfigurationFromData:(NSData *)data error:(NSError **)error {
    return NMKMain(error) ? NMKParse(data, error) : nil;
}
- (instancetype)initWithConfigurationData:(NSData *)data changeHandler:(NMKChangeHandler)handler error:(NSError **)error {
    if (!NMKMain(error)) return nil;
    if (!handler) { NMKFail(error, 3, @"A host change handler is required."); return nil; }
    NSDictionary *config = [NMKMenuController validatedConfigurationFromData:data error:error];
    if (!config) return nil;
    self = [super init];
    if (self) {
        _configuration = config; _changeHandler = [handler copy];
        NSMutableDictionary *appearance = [@{@"style": @"system", @"accent_color": @"#007AFF", @"panel_width": @420,
                                            @"panel_height": @580, @"font_size": @17, @"bubble_size": @48} mutableCopy];
        [appearance addEntriesFromDictionary:config[@"appearance"] ?: @{}]; _appearance = [appearance copy];
        _tabOffsets = [NSMutableDictionary dictionary];
        _storageKey = [config[@"namespace"] stringByAppendingString:@".schema1.values"];
        id old = [NSUserDefaults.standardUserDefaults objectForKey:_storageKey];
        NSDictionary *saved = [old isKindOfClass:NSDictionary.class] ? old : @{};
        _values = [NSMutableDictionary dictionary];
        NSMutableDictionary *items = [NSMutableDictionary dictionary];
        for (NSDictionary *tab in config[@"tabs"]) for (NSDictionary *item in tab[@"items"]) {
            NSString *identifier = item[@"id"]; items[identifier] = item;
            if (![item[@"type"] isEqualToString:@"action"]) {
                id value = saved[identifier]; _values[identifier] = NMKValidValue(item, value) ? value : item[@"default"];
            }
        }
        _itemsByID = [items copy];
    }
    return self;
}
- (NSDictionary<NSString *, id> *)currentValues {
    NSAssert(NSThread.isMainThread, @"Read menu values on the main thread.");
    return [self.values copy];
}
- (BOOL)compactDark {
    return [self.appearance[@"style"] isEqual:@"compact-dark"] || [self.appearance[@"style"] isEqual:@"primary-study"];
}
- (UIColor *)accentColor {
    unsigned int rgb = 0;
    [[NSScanner scannerWithString:[self.appearance[@"accent_color"] substringFromIndex:1]] scanHexInt:&rgb];
    return [UIColor colorWithRed:((rgb >> 16) & 255) / 255.0 green:((rgb >> 8) & 255) / 255.0 blue:(rgb & 255) / 255.0 alpha:1];
}
- (UIColor *)labelColor { return self.compactDark ? UIColor.whiteColor : UIColor.labelColor; }
- (UIColor *)secondaryColor { return self.compactDark ? [UIColor colorWithWhite:0.72 alpha:1] : UIColor.secondaryLabelColor; }
- (UIFont *)menuFont:(CGFloat)offset weight:(UIFontWeight)weight {
    CGFloat size = MAX(12, [self.appearance[@"font_size"] doubleValue] + offset);
    return [UIFontMetrics.defaultMetrics scaledFontForFont:[UIFont systemFontOfSize:size weight:weight] maximumPointSize:36];
}
- (BOOL)installInHostViewController:(UIViewController *)host error:(NSError **)error {
    if (!NMKMain(error)) return NO;
    if (self.handlingChange || self.overlay) return NMKFail(error, 4, @"Menu is already installed or handling a change.");
    UIWindow *window = host.isViewLoaded ? host.view.window : nil;
    UIApplication *application = UIApplication.sharedApplication;
    BOOL activeContext = window.windowScene ? window.windowScene.activationState == UISceneActivationStateForegroundActive :
        application.applicationState == UIApplicationStateActive && application.connectedScenes.count == 0;
    if (!window || window.hidden || window.alpha <= 0.01 || window.windowLevel != UIWindowLevelNormal || !activeContext) {
        return NMKFail(error, 4, @"Install after the host is visible in an active scene or active legacy app window.");
    }
    self.host = host; self.placedBubble = NO; self.placedPanel = NO; self.keyboardVisible = NO;
    self.overlay = [[NMKOverlayView alloc] initWithFrame:host.view.bounds];
    self.overlay.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.overlay.overrideUserInterfaceStyle = self.compactDark ? UIUserInterfaceStyleDark : UIUserInterfaceStyleUnspecified;
    self.overlay.tintColor = self.accentColor;
    __weak typeof(self) weakSelf = self;
    self.overlay.onLayout = ^{ [weakSelf layoutOverlay]; };
    self.panel = [[UIView alloc] init];
    self.panel.backgroundColor = self.compactDark ? [UIColor colorWithWhite:0.115 alpha:1] : UIColor.secondarySystemBackgroundColor;
    self.panel.layer.cornerRadius = self.compactDark ? 14 : 18;
    self.panel.layer.borderWidth = self.compactDark ? 1 : 0;
    self.panel.layer.borderColor = [UIColor colorWithWhite:0.38 alpha:1].CGColor;
    self.panel.clipsToBounds = YES; self.panel.hidden = YES;
    self.header = [[UIView alloc] init];
    self.header.backgroundColor = self.compactDark ? [UIColor colorWithRed:0.15 green:0.16 blue:0.18 alpha:1] : UIColor.clearColor;
    UIPanGestureRecognizer *panelPan = [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(dragPanel:)];
    panelPan.delegate = self; [self.header addGestureRecognizer:panelPan];
    self.heading = [[UILabel alloc] init]; self.heading.text = self.configuration[@"title"];
    self.heading.font = [self menuFont:0 weight:UIFontWeightSemibold]; self.heading.textColor = self.labelColor;
    self.heading.adjustsFontForContentSizeCategory = YES;
    self.closeButton = [UIButton buttonWithType:UIButtonTypeSystem];
    [self.closeButton setTitle:@"Close" forState:UIControlStateNormal];
    self.closeButton.titleLabel.font = [self menuFont:-3 weight:UIFontWeightMedium];
    [self.closeButton addTarget:self action:@selector(closePanel) forControlEvents:UIControlEventTouchUpInside];
    [self.header addSubview:self.heading]; [self.header addSubview:self.closeButton];
    self.tabScroll = [[UIScrollView alloc] init]; self.tabScroll.showsHorizontalScrollIndicator = NO;
    self.tabStack = [[UIStackView alloc] init]; self.tabStack.spacing = 8;
    self.tabStack.axis = self.compactDark ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    [self.tabScroll addSubview:self.tabStack]; [self pinStack:self.tabStack inScroll:self.tabScroll horizontal:!self.compactDark];
    NSArray *tabs = self.configuration[@"tabs"];
    for (NSUInteger index = 0; index < tabs.count; index++) {
        UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem]; button.tag = (NSInteger)index;
        [button setTitle:tabs[index][@"title"] forState:UIControlStateNormal];
        button.titleLabel.font = [self menuFont:-3 weight:UIFontWeightMedium];
        button.titleLabel.numberOfLines = self.compactDark ? 2 : 1;
        button.contentEdgeInsets = UIEdgeInsetsMake(8, 12, 8, 12);
        [button.heightAnchor constraintGreaterThanOrEqualToConstant:44].active = YES;
        [button addTarget:self action:@selector(selectTab:) forControlEvents:UIControlEventTouchUpInside];
        [self.tabStack addArrangedSubview:button];
    }
    self.bodyScroll = [[UIScrollView alloc] init]; self.bodyScroll.alwaysBounceVertical = YES;
    self.bodyScroll.keyboardDismissMode = UIScrollViewKeyboardDismissModeInteractive;
    self.rows = [[UIStackView alloc] init]; self.rows.axis = UILayoutConstraintAxisVertical; self.rows.spacing = self.compactDark ? 12 : 16;
    [self.bodyScroll addSubview:self.rows]; [self pinStack:self.rows inScroll:self.bodyScroll horizontal:NO];
    self.status = [[UILabel alloc] init]; self.status.numberOfLines = 2;
    self.status.font = [self menuFont:-5 weight:UIFontWeightRegular]; self.status.textColor = self.secondaryColor;
    for (UIView *view in @[self.header, self.tabScroll, self.bodyScroll, self.status]) [self.panel addSubview:view];
    [self.overlay addSubview:self.panel];
    self.bubble = [UIButton buttonWithType:UIButtonTypeSystem];
    self.bubble.backgroundColor = self.accentColor; self.bubble.tintColor = UIColor.whiteColor;
    [self.bubble setTitle:@"≡" forState:UIControlStateNormal];
    self.bubble.titleLabel.font = [UIFont systemFontOfSize:28 weight:UIFontWeightMedium];
    self.bubble.accessibilityLabel = @"Open settings menu";
    [self.bubble addTarget:self action:@selector(togglePanel) forControlEvents:UIControlEventTouchUpInside];
    [self.bubble addGestureRecognizer:[[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(dragBubble:)]];
    [self.overlay addSubview:self.bubble]; [host.view addSubview:self.overlay];
    [self layoutOverlay]; [self buildRows];
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    [center addObserver:self selector:@selector(keyboardChanged:) name:UIKeyboardWillChangeFrameNotification object:nil];
    [center addObserver:self selector:@selector(keyboardChanged:) name:UIKeyboardWillHideNotification object:nil];
    [self.overlay setNeedsLayout];
    return YES;
}
- (void)pinStack:(UIStackView *)stack inScroll:(UIScrollView *)scroll horizontal:(BOOL)horizontal {
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    UILayoutGuide *content = scroll.contentLayoutGuide, *frame = scroll.frameLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [stack.leadingAnchor constraintEqualToAnchor:content.leadingAnchor],
        [stack.trailingAnchor constraintEqualToAnchor:content.trailingAnchor],
        [stack.topAnchor constraintEqualToAnchor:content.topAnchor],
        [stack.bottomAnchor constraintEqualToAnchor:content.bottomAnchor],
        horizontal ? [stack.heightAnchor constraintEqualToAnchor:frame.heightAnchor] : [stack.widthAnchor constraintEqualToAnchor:frame.widthAnchor]
    ]];
}
- (void)layoutOverlay {
    if (!self.overlay) return;
    CGRect safe = UIEdgeInsetsInsetRect(self.overlay.bounds, self.overlay.safeAreaInsets);
    CGFloat width = MAX(0, MIN([self.appearance[@"panel_width"] doubleValue], safe.size.width - 16));
    CGFloat height = MAX(0, MIN([self.appearance[@"panel_height"] doubleValue], safe.size.height - 16));
    if ([self.appearance[@"style"] isEqual:@"primary-study"]) {
        // Proven primary layout geometry; tiny/transitional bounds get a zero
        // clamp rather than a negative frame. Fonts/icons remain original kit UI.
        CGFloat availableWidth = MAX(safe.size.width, 1), availableHeight = MAX(safe.size.height, 1);
        CGFloat proposed = self.overlay.bounds.size.width > self.overlay.bounds.size.height ?
            0.76 * self.overlay.bounds.size.width : availableWidth - 16;
        width = MAX(0, MIN(MIN(proposed, availableWidth - 16), 680));
        height = MAX(0, MIN(0.86 * availableHeight, 365));
    }
    if (!self.placedPanel) { self.panelCenter = CGPointMake(CGRectGetMidX(safe), CGRectGetMidY(safe)); self.placedPanel = YES; }
    self.panel.bounds = CGRectMake(0, 0, width, height); self.panel.center = self.panelCenter; [self clampPanel];
    CGFloat headerHeight = MIN(52, MAX(44, height * 0.18)), tabHeight = MIN(48, MAX(44, height * 0.16));
    CGFloat statusHeight = height >= 280 ? 48 : 0;
    self.header.frame = CGRectMake(0, 0, width, headerHeight);
    self.heading.frame = CGRectMake(14, 6, MAX(0, width - 98), MAX(0, headerHeight - 12));
    self.closeButton.frame = CGRectMake(MAX(0, width - 78), 0, 72, headerHeight);
    if (self.compactDark) {
        CGFloat sidebar = MIN(width * 0.32, width >= 590 ? 86 : 80);
        self.tabScroll.frame = CGRectMake(8, headerHeight + 8, MAX(0, sidebar), MAX(0, height - headerHeight - statusHeight - 16));
        self.bodyScroll.frame = CGRectMake(sidebar + 20, headerHeight + 8, MAX(0, width - sidebar - 34), MAX(0, height - headerHeight - statusHeight - 16));
    } else {
        self.tabScroll.frame = CGRectMake(10, headerHeight + 4, MAX(0, width - 20), tabHeight);
        CGFloat bodyTop = headerHeight + tabHeight + 16;
        self.bodyScroll.frame = CGRectMake(14, bodyTop, MAX(0, width - 28), MAX(0, height - bodyTop - statusHeight - 10));
    }
    self.status.hidden = statusHeight == 0;
    self.status.frame = CGRectMake(14, MAX(0, height - statusHeight), MAX(0, width - 28), statusHeight);
    CGFloat bubbleSize = MAX(0, MIN([self.appearance[@"bubble_size"] doubleValue], MIN(safe.size.width, safe.size.height)));
    CGPoint previousCenter = self.bubble.center;
    self.bubble.bounds = CGRectMake(0, 0, bubbleSize, bubbleSize); self.bubble.layer.cornerRadius = bubbleSize / 2;
    self.bubble.center = self.placedBubble ? previousCenter : CGPointMake(CGRectGetMaxX(safe) - bubbleSize / 2 - 12, CGRectGetMinY(safe) + bubbleSize / 2 + 20);
    self.placedBubble = YES; [self clampBubble]; [self updateKeyboardInsets];
}
- (CGPoint)clampedCenter:(CGPoint)point size:(CGSize)size {
    CGRect safe = UIEdgeInsetsInsetRect(self.overlay.bounds, self.overlay.safeAreaInsets);
    CGFloat minX = CGRectGetMinX(safe) + size.width / 2, maxX = CGRectGetMaxX(safe) - size.width / 2;
    CGFloat minY = CGRectGetMinY(safe) + size.height / 2, maxY = CGRectGetMaxY(safe) - size.height / 2;
    return CGPointMake(maxX >= minX ? MIN(maxX, MAX(minX, point.x)) : CGRectGetMidX(safe),
                       maxY >= minY ? MIN(maxY, MAX(minY, point.y)) : CGRectGetMidY(safe));
}
- (void)clampPanel { self.panelCenter = [self clampedCenter:self.panel.center size:self.panel.bounds.size]; self.panel.center = self.panelCenter; }
- (void)clampBubble { self.bubble.center = [self clampedCenter:self.bubble.center size:self.bubble.bounds.size]; }
- (void)dragBubble:(UIPanGestureRecognizer *)gesture {
    CGPoint translation = [gesture translationInView:self.overlay];
    self.bubble.center = CGPointMake(self.bubble.center.x + translation.x, self.bubble.center.y + translation.y);
    [gesture setTranslation:CGPointZero inView:self.overlay]; [self clampBubble];
}
- (void)dragPanel:(UIPanGestureRecognizer *)gesture {
    CGPoint translation = [gesture translationInView:self.overlay];
    self.panel.center = CGPointMake(self.panel.center.x + translation.x, self.panel.center.y + translation.y);
    [gesture setTranslation:CGPointZero inView:self.overlay]; [self clampPanel]; [self updateKeyboardInsets];
}
- (BOOL)gestureRecognizer:(UIGestureRecognizer *)gesture shouldReceiveTouch:(UITouch *)touch {
    (void)gesture; return ![touch.view isDescendantOfView:self.closeButton];
}
- (void)keyboardChanged:(NSNotification *)notification {
    if (!NSThread.isMainThread) return;
    self.keyboardVisible = ![notification.name isEqual:UIKeyboardWillHideNotification];
    self.keyboardScreenFrame = [notification.userInfo[UIKeyboardFrameEndUserInfoKey] CGRectValue];
    [self updateKeyboardInsets];
    for (UIControl *control in self.controls.allValues) if (control.isFirstResponder) {
        CGRect rect = [control convertRect:control.bounds toView:self.bodyScroll];
        [self.bodyScroll scrollRectToVisible:CGRectInset(rect, 0, -8) animated:YES]; break;
    }
}
- (void)updateKeyboardInsets {
    CGFloat bottom = 0; UIWindow *window = self.overlay.window;
    if (self.keyboardVisible && window) {
        CGRect keyboard = [self.overlay convertRect:self.keyboardScreenFrame fromCoordinateSpace:window.screen.coordinateSpace];
        CGRect body = self.bodyScroll.frame;
        body = [self.panel convertRect:body toView:self.overlay];
        if (CGRectIntersectsRect(body, keyboard)) bottom = MIN(body.size.height, MAX(0, CGRectGetMaxY(body) - CGRectGetMinY(keyboard)));
    }
    self.bodyScroll.contentInset = UIEdgeInsetsMake(0, 0, bottom, 0);
    self.bodyScroll.scrollIndicatorInsets = self.bodyScroll.contentInset;
}
- (void)saveScrollOffset {
    if (self.bodyScroll) {
        NSString *tabID = self.configuration[@"tabs"][self.selectedTab][@"id"];
        self.tabOffsets[tabID] = [NSValue valueWithCGPoint:self.bodyScroll.contentOffset];
    }
}
- (void)restoreScrollOffset {
    NSString *tabID = self.configuration[@"tabs"][self.selectedTab][@"id"];
    NSValue *saved = self.tabOffsets[tabID]; CGPoint offset = saved ? saved.CGPointValue : CGPointZero;
    [self.rows layoutIfNeeded]; [self.bodyScroll layoutIfNeeded];
    CGFloat maxY = MAX(0, self.bodyScroll.contentSize.height - self.bodyScroll.bounds.size.height + self.bodyScroll.adjustedContentInset.bottom);
    self.bodyScroll.contentOffset = CGPointMake(0, MIN(maxY, MAX(0, offset.y)));
}
- (void)togglePanel {
    if (!self.panel.hidden) { [self closePanel]; return; }
    self.panel.hidden = NO; [self restoreScrollOffset]; self.bubble.accessibilityLabel = @"Close settings menu";
}
- (void)closePanel {
    [self.panel endEditing:YES]; [self saveScrollOffset]; [self dismissChoicePickerAnimated:YES];
    self.panel.hidden = YES; self.bubble.accessibilityLabel = @"Open settings menu";
}
- (void)selectTab:(UIButton *)button {
    if (button.tag < 0 || (NSUInteger)button.tag >= [self.configuration[@"tabs"] count]) return;
    [self.panel endEditing:YES]; [self saveScrollOffset];
    self.selectedTab = (NSUInteger)button.tag; [self buildRows];
}
- (void)buildRows {
    for (UIView *view in [self.rows.arrangedSubviews copy]) { [self.rows removeArrangedSubview:view]; [view removeFromSuperview]; }
    self.controls = [NSMutableDictionary dictionary]; self.valueLabels = [NSMutableDictionary dictionary];
    NSArray *tabs = self.configuration[@"tabs"];
    for (UIButton *button in self.tabStack.arrangedSubviews) {
        button.selected = button.tag >= 0 && (NSUInteger)button.tag == self.selectedTab;
        button.backgroundColor = button.selected ? [self.accentColor colorWithAlphaComponent:0.18] : UIColor.clearColor;
        [button setTitleColor:button.selected ? self.accentColor : self.labelColor forState:UIControlStateNormal];
        button.layer.cornerRadius = 8; button.accessibilityTraits = UIAccessibilityTraitButton | (button.selected ? UIAccessibilityTraitSelected : 0);
    }
    for (NSDictionary *item in tabs[self.selectedTab][@"items"]) {
        NSString *identifier = item[@"id"], *type = item[@"type"]; BOOL enabled = NMKEnabled(item);
        UIStackView *row = [[UIStackView alloc] init]; row.axis = UILayoutConstraintAxisVertical; row.spacing = 6;
        UILabel *label = [[UILabel alloc] init]; label.text = item[@"title"]; label.numberOfLines = 0;
        label.font = [self menuFont:0 weight:UIFontWeightRegular]; label.adjustsFontForContentSizeCategory = YES;
        label.textColor = enabled ? self.labelColor : self.secondaryColor; [row addArrangedSubview:label];
        UIControl *control;
        if ([type isEqualToString:@"toggle"]) {
            UISwitch *toggle = [[UISwitch alloc] init]; toggle.onTintColor = self.accentColor; control = toggle;
        } else if ([type isEqualToString:@"slider"]) {
            UISlider *slider = [[UISlider alloc] init]; slider.minimumValue = [item[@"min"] floatValue]; slider.maximumValue = [item[@"max"] floatValue];
            slider.continuous = NO; control = slider;
            UILabel *value = [[UILabel alloc] init]; value.font = [self menuFont:-5 weight:UIFontWeightRegular]; value.textColor = self.secondaryColor;
            self.valueLabels[identifier] = value; [row addArrangedSubview:value];
        } else if ([type isEqualToString:@"text"]) {
            UITextField *text = [[UITextField alloc] init]; text.borderStyle = UITextBorderStyleRoundedRect;
            text.font = [self menuFont:0 weight:UIFontWeightRegular]; text.textColor = self.labelColor;
            text.adjustsFontForContentSizeCategory = YES;
            text.autocorrectionType = UITextAutocorrectionTypeNo; text.autocapitalizationType = UITextAutocapitalizationTypeNone;
            text.returnKeyType = UIReturnKeyDone; text.delegate = self; control = text;
        } else {
            UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem]; button.titleLabel.numberOfLines = 0;
            button.titleLabel.font = [self menuFont:-2 weight:UIFontWeightMedium]; control = button;
        }
        control.accessibilityIdentifier = identifier; control.accessibilityLabel = item[@"title"];
        control.enabled = enabled; control.alpha = enabled ? 1 : 0.5;
        UIControlEvents event = [type isEqual:@"text"] ? UIControlEventEditingDidEnd :
            (([type isEqual:@"choice"] || [type isEqual:@"action"]) ? UIControlEventTouchUpInside : UIControlEventValueChanged);
        [control addTarget:self action:@selector(controlChanged:) forControlEvents:event];
        [control.heightAnchor constraintGreaterThanOrEqualToConstant:44].active = YES;
        if ([type isEqual:@"toggle"]) {
            [row removeArrangedSubview:label]; [label removeFromSuperview];
            UIStackView *toggleRow = [[UIStackView alloc] initWithArrangedSubviews:@[label, control]];
            toggleRow.axis = UILayoutConstraintAxisHorizontal; toggleRow.alignment = UIStackViewAlignmentCenter; toggleRow.spacing = 12;
            [control setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
            [control setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
            [row addArrangedSubview:toggleRow];
        } else [row addArrangedSubview:control];
        self.controls[identifier] = control; [self updateControl:identifier];
        if (!enabled) {
            UILabel *reason = [[UILabel alloc] init]; reason.numberOfLines = 0;
            reason.text = item[@"disabled_reason"] ?: @"Unavailable";
            reason.font = [self menuFont:-5 weight:UIFontWeightRegular]; reason.textColor = self.secondaryColor;
            [row addArrangedSubview:reason]; control.accessibilityHint = reason.text;
        }
        [self.rows addArrangedSubview:row];
    }
    [self restoreScrollOffset];
}
- (void)updateControl:(NSString *)identifier {
    if (![identifier isKindOfClass:NSString.class]) return;
    UIControl *control = self.controls[identifier]; NSDictionary *item = self.itemsByID[identifier];
    NSString *type = item[@"type"]; id value = self.values[identifier];
    if ([type isEqual:@"toggle"]) [(UISwitch *)control setOn:[value boolValue]];
    else if ([type isEqual:@"slider"]) {
        [(UISlider *)control setValue:[value floatValue]];
        self.valueLabels[identifier].text = [NSString stringWithFormat:@"%.3g", [value doubleValue]];
    } else if ([type isEqual:@"choice"]) {
        [(UIButton *)control setTitle:[NSString stringWithFormat:@"%@  ▾", item[@"options"][[value unsignedIntegerValue]]] forState:UIControlStateNormal];
    } else if ([type isEqual:@"text"]) [(UITextField *)control setText:value];
    else [(UIButton *)control setTitle:@"Run" forState:UIControlStateNormal];
}
- (BOOL)applyValue:(id)value forIdentifier:(NSString *)identifier {
    if (![identifier isKindOfClass:NSString.class]) return NO;
    NSDictionary *item = self.itemsByID[identifier];
    if (!item || !NMKEnabled(item) || self.handlingChange) return NO;
    BOOL action = [item[@"type"] isEqual:@"action"];
    if ((action && value != nil) || (!action && !NMKValidValue(item, value))) { [self updateControl:identifier]; return NO; }
    self.handlingChange = YES; NSError *error = nil; BOOL accepted = NO;
    @try { accepted = self.changeHandler(identifier, value, &error); }
    @finally { self.handlingChange = NO; }
    if (accepted && value) {
        self.values[identifier] = [value copy];
        [NSUserDefaults.standardUserDefaults setObject:[self.values copy] forKey:self.storageKey];
    }
    self.status.text = accepted ? @"Applied" : (error.localizedDescription ?: @"Host declined this change");
    self.status.textColor = accepted ? self.secondaryColor : UIColor.systemRedColor;
    [self updateControl:identifier]; [self saveScrollOffset];
    UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification, self.status.text);
    return accepted;
}
- (void)controlChanged:(UIControl *)control {
    NSString *identifier = control.accessibilityIdentifier;
    if (![identifier isKindOfClass:NSString.class]) return;
    NSDictionary *item = self.itemsByID[identifier];
    if (!item || self.controls[identifier] != control || !NMKEnabled(item) || self.handlingChange) return;
    NSString *type = item[@"type"]; id value = nil;
    if ([type isEqual:@"choice"]) { [self presentChoicePicker:identifier]; return; }
    if ([type isEqual:@"toggle"]) value = @([(UISwitch *)control isOn]);
    else if ([type isEqual:@"slider"]) value = @(MIN([item[@"max"] doubleValue], MAX([item[@"min"] doubleValue], [(UISlider *)control value])));
    else if ([type isEqual:@"text"]) value = [(UITextField *)control text] ?: @"";
    [self applyValue:value forIdentifier:identifier];
}
- (BOOL)textField:(UITextField *)field shouldChangeCharactersInRange:(NSRange)range replacementString:(NSString *)string {
    NSString *identifier = field.accessibilityIdentifier;
    if (![identifier isKindOfClass:NSString.class]) return NO;
    NSDictionary *item = self.itemsByID[identifier];
    if (!NMKEnabled(item) || self.controls[identifier] != field || NSMaxRange(range) > field.text.length) return NO;
    return NMKValidValue(item, [(field.text ?: @"") stringByReplacingCharactersInRange:range withString:string]);
}
- (BOOL)textFieldShouldReturn:(UITextField *)field { [field resignFirstResponder]; return YES; }
- (void)presentChoicePicker:(NSString *)identifier {
    NSDictionary *item = self.itemsByID[identifier]; UIViewController *host = self.host;
    if (!NMKEnabled(item) || self.choiceNavigation || !host.view.window) return;
    [self.panel endEditing:YES]; [self saveScrollOffset];
    if (host.presentedViewController) { self.status.text = @"Close the current dialog before opening choices."; return; }
    NMKChoicePickerController *picker = [[NMKChoicePickerController alloc] initWithStyle:UITableViewStyleInsetGrouped];
    picker.options = item[@"options"]; picker.selectedIndex = [self.values[identifier] unsignedIntegerValue];
    picker.title = item[@"title"]; picker.optionFont = [self menuFont:0 weight:UIFontWeightRegular];
    __weak typeof(self) weakSelf = self;
    picker.onSelection = ^(NSUInteger index) { [weakSelf applyValue:@(index) forIdentifier:identifier]; [weakSelf dismissChoicePickerAnimated:YES]; };
    picker.onCancel = ^{ [weakSelf dismissChoicePickerAnimated:YES]; };
    UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:picker];
    navigation.modalPresentationStyle = UIModalPresentationPageSheet;
    navigation.overrideUserInterfaceStyle = self.compactDark ? UIUserInterfaceStyleDark : UIUserInterfaceStyleUnspecified;
    navigation.view.tintColor = self.accentColor; navigation.view.layer.cornerRadius = 18;
    self.choiceNavigation = navigation;
    [host presentViewController:navigation animated:YES completion:nil]; navigation.presentationController.delegate = self;
}
- (void)dismissChoicePickerAnimated:(BOOL)animated {
    UINavigationController *navigation = self.choiceNavigation; self.choiceNavigation = nil;
    NMKChoicePickerController *picker = (NMKChoicePickerController *)navigation.viewControllers.firstObject;
    [picker prepareForDismissal]; [navigation dismissViewControllerAnimated:animated completion:nil];
}
- (void)presentationControllerDidDismiss:(UIPresentationController *)presentationController {
    if (presentationController.presentedViewController == self.choiceNavigation) {
        [(NMKChoicePickerController *)self.choiceNavigation.viewControllers.firstObject prepareForDismissal];
        self.choiceNavigation = nil;
    }
}
- (BOOL)uninstallWithError:(NSError **)error {
    if (!NMKMain(error)) return NO;
    if (self.handlingChange) return NMKFail(error, 4, @"Uninstall after the current callback returns.");
    // Teardown must not turn a half-edited field into a new host operation.
    self.handlingChange = YES; [self.panel endEditing:YES]; self.handlingChange = NO;
    [self saveScrollOffset]; [self dismissChoicePickerAnimated:NO];
    [NSNotificationCenter.defaultCenter removeObserver:self name:UIKeyboardWillChangeFrameNotification object:nil];
    [NSNotificationCenter.defaultCenter removeObserver:self name:UIKeyboardWillHideNotification object:nil];
    self.overlay.onLayout = nil; [self.overlay removeFromSuperview]; self.overlay = nil;
    self.panel = nil; self.header = nil; self.bubble = nil; self.heading = nil; self.closeButton = nil;
    self.tabScroll = nil; self.tabStack = nil; self.bodyScroll = nil; self.rows = nil; self.status = nil;
    self.controls = nil; self.valueLabels = nil; self.host = nil; self.keyboardVisible = NO;
    // Session tab/scroll positions remain in this controller; host state and preferences stay untouched.
    return YES;
}
- (void)dealloc {
    [NSNotificationCenter.defaultCenter removeObserver:self];
    NMKOverlayView *overlay = _overlay; UINavigationController *navigation = _choiceNavigation;
    NSArray<UIControl *> *controls = _controls.allValues;
    dispatch_block_t cleanup = ^{
        for (UIControl *control in controls) {
            [control removeTarget:nil action:NULL forControlEvents:UIControlEventAllEvents];
            if ([control isKindOfClass:UITextField.class]) [(UITextField *)control setDelegate:nil];
        }
        [(NMKChoicePickerController *)navigation.viewControllers.firstObject prepareForDismissal];
        [navigation dismissViewControllerAnimated:NO completion:nil];
        overlay.onLayout = nil; [overlay removeFromSuperview];
    };
    if (NSThread.isMainThread) cleanup(); else if (overlay || navigation) dispatch_async(dispatch_get_main_queue(), cleanup);
}
@end
