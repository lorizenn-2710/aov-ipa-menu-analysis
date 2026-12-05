#import "NMKFeatureRegistry.h"
#import <CoreFoundation/CoreFoundation.h>
#import <math.h>

NSString * const NMKFeatureErrorDomain = @"NativeMenuKit.Features";

static BOOL NMKFError(NSError **error, NSInteger code, NSString *message) {
    if (error) *error = [NSError errorWithDomain:NMKFeatureErrorDomain code:code
                                      userInfo:@{NSLocalizedDescriptionKey: message}];
    return NO;
}
static BOOL NMKFMain(NSError **error) {
    return NSThread.isMainThread || NMKFError(error, 100, @"Feature APIs require the main thread.");
}
static BOOL NMKFBool(id v) {
    return [v isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)v) == CFBooleanGetTypeID();
}
static BOOL NMKFNumber(id v) {
    return [v isKindOfClass:NSNumber.class] && !NMKFBool(v) && isfinite([v doubleValue]);
}
static BOOL NMKFInteger(id v) {
    return NMKFNumber(v) && !CFNumberIsFloatType((__bridge CFNumberRef)v);
}
static BOOL NMKFIdentifier(id v) {
    if (![v isKindOfClass:NSString.class] || [v length] < 1 || [v length] > 64) return NO;
    NSString *alphabet = @"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
    if ([alphabet rangeOfString:[v substringToIndex:1]].location == NSNotFound) return NO;
    NSCharacterSet *allowed = [NSCharacterSet characterSetWithCharactersInString:
        [alphabet stringByAppendingString:@"0123456789_.-"]];
    return [v rangeOfCharacterFromSet:allowed.invertedSet].location == NSNotFound;
}
static BOOL NMKFType(id v) {
    return [v isKindOfClass:NSString.class] && [@[@"toggle", @"slider", @"choice", @"action", @"text"] containsObject:v];
}

@interface NMKFeatureContext ()
@property (nonatomic, weak, readwrite) UIViewController *host;
@property (nonatomic, strong, readwrite) UIView *ownedContainer;
@property (nonatomic, readwrite, getter=isValid) BOOL valid;
@property (nonatomic, strong) NSMutableArray<dispatch_block_t> *cleanups;
@end

@implementation NMKFeatureContext
- (instancetype)initWithHost:(UIViewController *)host {
    self = [super init];
    if (self) {
        _host = host; _valid = NSThread.isMainThread && host.isViewLoaded && host.view.window != nil;
        _cleanups = [NSMutableArray array];
        // Allocate the empty feature layer before the menu installs, even when
        // a custom feature attaches its first view from a later action callback.
        if (_valid) {
            UIView *container = [[UIView alloc] initWithFrame:host.view.bounds];
            container.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
            container.backgroundColor = UIColor.clearColor; container.userInteractionEnabled = NO;
            container.accessibilityElementsHidden = YES;
            [host.view addSubview:container]; _ownedContainer = container;
        }
    }
    return self;
}
- (BOOL)attachOwnedView:(UIView *)view error:(NSError **)error {
    if (!NMKFMain(error)) return NO;
    UIViewController *host = self.host;
    if (!self.valid || !host.isViewLoaded || !host.view.window || self.ownedContainer.superview != host.view)
        return NMKFError(error, 101, @"Feature host is not attached.");
    if (!view || view.superview) return NMKFError(error, 102, @"Only an unattached module-owned view may be attached.");
    [self.ownedContainer addSubview:view]; return YES;
}
- (BOOL)addCleanup:(dispatch_block_t)cleanup error:(NSError **)error {
    if (!NMKFMain(error)) return NO;
    if (!self.valid || !cleanup) return NMKFError(error, 101, @"Cannot register cleanup on an invalid feature context.");
    [self.cleanups addObject:[cleanup copy]]; return YES;
}
- (void)invalidate {
    NSAssert(NSThread.isMainThread, @"Invalidate features on main thread.");
    if (!self.valid) return;
    self.valid = NO;
    NSArray *callbacks = [self.cleanups copy]; [self.cleanups removeAllObjects];
    for (dispatch_block_t cleanup in callbacks.reverseObjectEnumerator) cleanup();
    [self.ownedContainer removeFromSuperview]; self.ownedContainer = nil; self.menu = nil;
}
@end

// Reject duplicate keys before the system JSON parser normalizes them. Escaped
// representations of the same key are decoded before comparison.
static NSDictionary *NMKFManifest(NSData *data, NSError **error) {
    if (![data isKindOfClass:NSData.class] || data.length > 256 * 1024) {
        NMKFError(error, 110, @"Feature manifest exceeds its data limit."); return nil;
    }
    NSString *s = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    if (!s) { NMKFError(error, 110, @"Feature manifest must be UTF-8 JSON."); return nil; }
    NSMutableArray *stack = [NSMutableArray array];
    for (NSUInteger i = 0; i < s.length; i++) {
        unichar c = [s characterAtIndex:i];
        if (c == '"') {
            NSUInteger start = i; BOOL closed = NO;
            while (++i < s.length) { unichar t = [s characterAtIndex:i]; if (t == '\\') { i++; continue; } if (t == '"') { closed = YES; break; } }
            if (!closed) { NMKFError(error, 110, @"Invalid manifest string."); return nil; }
            id top = stack.lastObject;
            if ([top isKindOfClass:NSMutableDictionary.class] && [top[@"key"] boolValue]) {
                NSString *literal = [s substringWithRange:NSMakeRange(start, i - start + 1)];
                NSData *kd = [[NSString stringWithFormat:@"[%@]", literal] dataUsingEncoding:NSUTF8StringEncoding];
                NSArray *decoded = [NSJSONSerialization JSONObjectWithData:kd options:0 error:nil];
                id key = decoded.firstObject; NSMutableSet *keys = top[@"keys"];
                if (![key isKindOfClass:NSString.class] || [keys containsObject:key]) {
                    NMKFError(error, 110, @"Invalid or duplicate manifest key."); return nil;
                }
                [keys addObject:key]; top[@"key"] = @NO;
            }
        } else if (c == '{' || c == '[') {
            if (stack.count >= 16) { NMKFError(error, 110, @"Manifest nesting exceeds its limit."); return nil; }
            [stack addObject:c == '{' ? [@{@"key": @YES, @"keys": [NSMutableSet set]} mutableCopy] : NSNull.null];
        } else if (c == '}' || c == ']') {
            if (!stack.count) { NMKFError(error, 110, @"Invalid manifest nesting."); return nil; }
            [stack removeLastObject];
        } else if (c == ',' && [stack.lastObject isKindOfClass:NSMutableDictionary.class]) stack.lastObject[@"key"] = @YES;
    }
    id root = [NSJSONSerialization JSONObjectWithData:data options:0 error:error];
    if (![root isKindOfClass:NSDictionary.class] || [root count] != 2 || !root[@"schema_version"] || !root[@"features"] ||
        !NMKFInteger(root[@"schema_version"]) || [root[@"schema_version"] doubleValue] != 1 ||
        ![root[@"features"] isKindOfClass:NSArray.class] || [root[@"features"] count] > 128) {
        NMKFError(error, 110, @"Invalid feature manifest schema."); return nil;
    }
    NSMutableDictionary *types = [NSMutableDictionary dictionary];
    for (id feature in root[@"features"]) {
        if (![feature isKindOfClass:NSDictionary.class] || [feature count] != 2 ||
            !NMKFIdentifier(feature[@"id"]) || !NMKFType(feature[@"type"]) || types[feature[@"id"]]) {
            NMKFError(error, 110, @"Invalid or duplicate feature declaration."); return nil;
        }
        types[feature[@"id"]] = feature[@"type"];
    }
    return types;
}

@interface NMKFeatureRegistry ()
@property (nonatomic, strong) NMKFeatureContext *context;
@property (nonatomic, strong) NSMutableDictionary<NSString *, NSString *> *types;
@property (nonatomic, strong) NSMutableDictionary<NSString *, NMKRegisteredFeatureHandler> *handlers;
@property (nonatomic, copy) NSDictionary<NSString *, NSDictionary *> *enabledItems;
@property (nonatomic, copy) NSDictionary *validatedConfiguration;
@property (nonatomic) BOOL validated;
@property (nonatomic) BOOL handling;
@end

@implementation NMKFeatureRegistry
- (instancetype)initWithContext:(NMKFeatureContext *)context {
    self = [super init];
    if (self) { _context = context; _types = [NSMutableDictionary dictionary]; _handlers = [NSMutableDictionary dictionary]; }
    return self;
}
- (NSDictionary<NSString *,NSString *> *)registeredTypes { return [self.types copy]; }
- (BOOL)registerIdentifier:(NSString *)identifier type:(NSString *)type handler:(NMKRegisteredFeatureHandler)handler error:(NSError **)error {
    if (!NMKFMain(error)) return NO;
    if (!self.context.isValid || self.validated || !NMKFIdentifier(identifier) || !NMKFType(type) || !handler || self.types[identifier] || self.types.count >= 128)
        return NMKFError(error, 111, @"Invalid, duplicate or late feature registration.");
    self.types[identifier] = type; self.handlers[identifier] = [handler copy]; return YES;
}
- (BOOL)validateMenuConfiguration:(NSDictionary *)configuration featureManifestData:(NSData *)manifestData error:(NSError **)error {
    if (!NMKFMain(error)) return NO;
    if (!self.context.isValid || self.validated || ![configuration isKindOfClass:NSDictionary.class] || ![NSJSONSerialization isValidJSONObject:configuration])
        return NMKFError(error, 112, @"Invalid registry or menu configuration.");
    NSData *serialized = [NSJSONSerialization dataWithJSONObject:configuration options:0 error:error];
    if (!serialized || serialized.length > 1024 * 1024) return NMKFError(error, 112, @"Menu configuration exceeds its serialized size limit.");
    NSDictionary *validated = [NMKMenuController validatedConfigurationFromData:serialized error:error];
    if (!validated) return NO;
    NSDictionary *declared = NMKFManifest(manifestData, error);
    if (!declared) return NO;
    if (![declared isEqualToDictionary:self.types]) return NMKFError(error, 112, @"Feature manifest does not match compiled registrations.");
    NSMutableDictionary *enabled = [NSMutableDictionary dictionary]; NSMutableSet *seen = [NSMutableSet set];
    for (id tab in validated[@"tabs"]) {
        if (![tab isKindOfClass:NSDictionary.class] || ![tab[@"items"] isKindOfClass:NSArray.class])
            return NMKFError(error, 112, @"Invalid menu tab.");
        for (id item in tab[@"items"]) {
            if (![item isKindOfClass:NSDictionary.class] || !NMKFIdentifier(item[@"id"]) || !NMKFType(item[@"type"]) || [seen containsObject:item[@"id"]])
                return NMKFError(error, 112, @"Invalid or duplicate menu item.");
            NSString *identifier = item[@"id"]; [seen addObject:identifier];
            if (item[@"enabled"] && !NMKFBool(item[@"enabled"])) return NMKFError(error, 112, @"enabled must be a boolean.");
            if (item[@"enabled"] && ![item[@"enabled"] boolValue]) continue;
            if (![self.types[identifier] isEqualToString:item[@"type"]])
                return NMKFError(error, 113, @"Enabled menu item has no matching typed feature handler.");
            enabled[identifier] = item;
        }
    }
    self.enabledItems = [enabled copy]; self.validatedConfiguration = validated; self.validated = YES; return YES;
}
- (BOOL)validValue:(id)value item:(NSDictionary *)item {
    NSString *type = item[@"type"];
    if ([type isEqualToString:@"action"]) return value == nil;
    if ([type isEqualToString:@"toggle"]) return NMKFBool(value);
    if ([type isEqualToString:@"slider"]) return NMKFNumber(value) && [value doubleValue] >= [item[@"min"] doubleValue] && [value doubleValue] <= [item[@"max"] doubleValue];
    if ([type isEqualToString:@"choice"]) return NMKFInteger(value) && [value doubleValue] >= 0 && [value doubleValue] < [item[@"options"] count];
    if ([type isEqualToString:@"text"]) {
        if (![value isKindOfClass:NSString.class] || [value length] > [item[@"max_length"] unsignedIntegerValue]) return NO;
        for (NSUInteger i = 0; i < [value length]; i++) {
            unichar c = [value characterAtIndex:i];
            if (c <= 0x1f || (c >= 0x7f && c <= 0x9f) || c == 0x2028 || c == 0x2029) return NO;
        }
        return YES;
    }
    return NO;
}
- (BOOL)applyIdentifier:(NSString *)identifier value:(id)value error:(NSError **)error {
    if (!NMKFMain(error)) return NO;
    NSDictionary *item = self.enabledItems[identifier];
    UIViewController *host = self.context.host;
    if (!self.validated || self.handling || !self.context.isValid || !host.isViewLoaded || !host.view.window || self.context.ownedContainer.superview != host.view)
        return NMKFError(error, 114, @"Feature context is not ready or is already handling a change.");
    if (!item || ![self validValue:value item:item]) return NMKFError(error, 114, @"Disabled, unknown or wrongly typed feature value.");
    NSError *handlerError = nil;
    self.handling = YES; BOOL accepted = self.handlers[identifier](self.context, value, &handlerError); self.handling = NO;
    if (!accepted) {
        if (handlerError) { if (error) *error = handlerError; }
        else NMKFError(error, 115, @"Feature handler declined the change.");
    }
    return accepted;
}
- (BOOL)restoreValues:(NSDictionary<NSString *,id> *)values configuration:(NSDictionary *)configuration error:(NSError **)error {
    if (!NMKFMain(error)) return NO;
    if (!self.validated || ![values isKindOfClass:NSDictionary.class] ||
        ![configuration isKindOfClass:NSDictionary.class] || ![configuration isEqualToDictionary:self.validatedConfiguration])
        return NMKFError(error, 114, @"Registry must be validated against this configuration before restoration.");
    // Configuration order is deterministic. Actions and disabled items are never replayed.
    for (NSDictionary *tab in self.validatedConfiguration[@"tabs"]) for (NSDictionary *item in tab[@"items"]) {
        NSString *identifier = item[@"id"];
        if (!self.enabledItems[identifier] || [item[@"type"] isEqualToString:@"action"]) continue;
        if (![self applyIdentifier:identifier value:values[identifier] error:error]) return NO;
    }
    return YES;
}
@end
