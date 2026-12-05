// Add to an iOS XCTest target with core + registry sources. No autoloader/factory
// is needed for these unit cases. These tests have not run on Linux.
#import <XCTest/XCTest.h>
#import "NMKFeatureRegistry.h"

@interface NMKFeatureRegistryTests : XCTestCase
@end
@implementation NMKFeatureRegistryTests
- (void)withContext:(void (^)(NMKFeatureContext *))body {
    dispatch_block_t block = ^{
        // An owned hidden window attaches UIView.window without changing the
        // app's key window, root controller or scene during registry unit tests.
        UIWindow *window = [[UIWindow alloc] initWithFrame:CGRectMake(0, 0, 390, 844)];
        UIViewController *host = [[UIViewController alloc] init];
        window.rootViewController = host;
        if (host.view.window != window) [window addSubview:host.view];
        NMKFeatureContext *context = [[NMKFeatureContext alloc] initWithHost:host];
        XCTAssertTrue(context.valid);
        body(context); [context invalidate]; window.rootViewController = nil;
    };
    if (NSThread.isMainThread) block(); else dispatch_sync(dispatch_get_main_queue(), block);
}
- (NSDictionary *)menu:(NSArray *)items {
    return @{@"schema_version":@1, @"namespace":@"org.example.NMKRegistryTests", @"title":@"Registry test",
             @"tabs":@[@{@"id":@"main", @"title":@"Main", @"items":items}]};
}
- (NSData *)manifest:(NSArray *)features {
    return [NSJSONSerialization dataWithJSONObject:@{@"schema_version":@1, @"features":features} options:0 error:nil];
}
- (void)testDuplicateRegistrationRejected {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; NMKFeatureRegistry *r = [[NMKFeatureRegistry alloc] initWithContext:c];
        NMKRegisteredFeatureHandler h = ^BOOL(NMKFeatureContext *ctx, id v, NSError **e) { return YES; };
        XCTAssertTrue([r registerIdentifier:@"a" type:@"toggle" handler:h error:&error]);
        XCTAssertFalse([r registerIdentifier:@"a" type:@"toggle" handler:h error:&error]); XCTAssertEqual(error.code, 111);
    }];
}
- (void)testManifestDoesNotInheritCompiledHandlers {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; NMKFeatureRegistry *r = [[NMKFeatureRegistry alloc] initWithContext:c];
        [r registerIdentifier:@"a" type:@"toggle" handler:^BOOL(NMKFeatureContext *ctx, id v, NSError **e) { return YES; } error:&error];
        NSDictionary *menu = [self menu:@[@{@"id":@"a", @"title":@"A", @"type":@"toggle", @"default":@YES}]];
        XCTAssertFalse([r validateMenuConfiguration:menu featureManifestData:[self manifest:@[]] error:&error]);
        XCTAssertEqual(error.code, 112);
    }];
}
- (void)testMalformedRangeRejectedWithoutCallingHandler {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; __block NSUInteger called = 0;
        NMKFeatureRegistry *r = [[NMKFeatureRegistry alloc] initWithContext:c];
        [r registerIdentifier:@"a" type:@"slider" handler:^BOOL(NMKFeatureContext *ctx, id v, NSError **e) { called++; return YES; } error:&error];
        NSDictionary *menu = [self menu:@[@{@"id":@"a", @"title":@"A", @"type":@"slider", @"default":@1, @"min":NSNull.null, @"max":@10}]];
        XCTAssertFalse([r validateMenuConfiguration:menu featureManifestData:[self manifest:@[@{@"id":@"a", @"type":@"slider"}]] error:&error]);
        XCTAssertNotNil(error); XCTAssertEqual(called, 0u);
    }];
}
- (void)testDisabledUnboundItemIsNeverRestoredOrCallable {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; NMKFeatureRegistry *r = [[NMKFeatureRegistry alloc] initWithContext:c];
        NSDictionary *menu = [self menu:@[@{@"id":@"missing", @"title":@"Missing", @"type":@"toggle", @"default":@YES,
                                         @"enabled":@NO, @"disabled_reason":@"No app adapter in this fixture."}]];
        XCTAssertTrue([r validateMenuConfiguration:menu featureManifestData:[self manifest:@[]] error:&error]);
        XCTAssertTrue([r restoreValues:@{@"missing":@YES} configuration:menu error:&error]);
        XCTAssertFalse([r applyIdentifier:@"missing" value:@YES error:&error]); XCTAssertEqual(error.code, 114);
    }];
}
- (void)testRestoreFollowsConfigurationOrderAndSkipsActions {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; NSMutableArray *calls = [NSMutableArray array]; NMKFeatureRegistry *r = [[NMKFeatureRegistry alloc] initWithContext:c];
        for (NSString *identifier in @[@"a", @"b", @"run"]) {
            [r registerIdentifier:identifier type:[identifier isEqualToString:@"run"] ? @"action" : @"toggle"
                handler:^BOOL(NMKFeatureContext *ctx, id v, NSError **e) { [calls addObject:identifier]; return YES; } error:&error];
        }
        NSDictionary *menu = [self menu:@[@{@"id":@"b", @"title":@"B", @"type":@"toggle", @"default":@NO},
            @{@"id":@"a", @"title":@"A", @"type":@"toggle", @"default":@YES}, @{@"id":@"run", @"title":@"Run", @"type":@"action"}]];
        NSData *manifest = [self manifest:@[@{@"id":@"a", @"type":@"toggle"}, @{@"id":@"b", @"type":@"toggle"}, @{@"id":@"run", @"type":@"action"}]];
        XCTAssertTrue([r validateMenuConfiguration:menu featureManifestData:manifest error:&error]);
        XCTAssertTrue([r restoreValues:@{@"a":@YES, @"b":@NO} configuration:menu error:&error]);
        XCTAssertEqualObjects(calls, (@[@"b", @"a"]));
    }];
}
- (void)testWrongEnabledTypeRejected {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; NMKFeatureRegistry *r = [[NMKFeatureRegistry alloc] initWithContext:c];
        [r registerIdentifier:@"a" type:@"toggle" handler:^BOOL(NMKFeatureContext *ctx, id v, NSError **e) { return YES; } error:&error];
        NSDictionary *menu = [self menu:@[@{@"id":@"a", @"title":@"A", @"type":@"choice", @"options":@[@"One", @"Two"], @"default":@0}]];
        XCTAssertFalse([r validateMenuConfiguration:menu featureManifestData:[self manifest:@[@{@"id":@"a", @"type":@"toggle"}]] error:&error]);
        XCTAssertEqual(error.code, 113);
    }];
}
- (void)testNumericToggleValueCannotCallFeature {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; __block NSUInteger calls = 0; NMKFeatureRegistry *r = [[NMKFeatureRegistry alloc] initWithContext:c];
        [r registerIdentifier:@"a" type:@"toggle" handler:^BOOL(NMKFeatureContext *ctx, id v, NSError **e) { calls++; return YES; } error:&error];
        NSDictionary *menu = [self menu:@[@{@"id":@"a", @"title":@"A", @"type":@"toggle", @"default":@YES}]];
        XCTAssertTrue([r validateMenuConfiguration:menu featureManifestData:[self manifest:@[@{@"id":@"a", @"type":@"toggle"}]] error:&error]);
        XCTAssertFalse([r applyIdentifier:@"a" value:@1 error:&error]); XCTAssertEqual(calls, 0u);
        XCTAssertTrue([r applyIdentifier:@"a" value:@YES error:&error]); XCTAssertEqual(calls, 1u);
    }];
}
- (void)testCleanupRunsReverseOrderAndRemovesOwnedView {
    [self withContext:^(NMKFeatureContext *c) {
        NSError *error = nil; NSMutableArray *calls = [NSMutableArray array]; UIView *view = [[UIView alloc] init];
        XCTAssertTrue([c attachOwnedView:view error:&error]);
        [c addCleanup:^{ [calls addObject:@1]; } error:&error]; [c addCleanup:^{ [calls addObject:@2]; } error:&error];
        UIView *container = c.ownedContainer; [c invalidate];
        XCTAssertEqualObjects(calls, (@[@2, @1])); XCTAssertNil(container.superview); XCTAssertFalse(c.isValid);
    }];
}
@end
