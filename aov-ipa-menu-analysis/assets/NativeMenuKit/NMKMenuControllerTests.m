// Add only to an iOS Unit Testing Bundle target. Not run/compiled on Linux.
#import <XCTest/XCTest.h>
#import "NMKMenuController.h"

// Internal entry points are declared only in the test target. They exercise the
// same validated accept/decline path used by UIKit controls and the choice sheet.
@interface NMKMenuController (Testing)
- (BOOL)applyValue:(id)value forIdentifier:(NSString *)identifier;
- (void)togglePanel;
- (void)closePanel;
@end

@interface NMKMenuControllerTests : XCTestCase
@end

@implementation NMKMenuControllerTests
- (void)onMain:(dispatch_block_t)block {
    if (NSThread.isMainThread) block(); else dispatch_sync(dispatch_get_main_queue(), block);
}
- (NSString *)configWithItem:(NSString *)item {
    return [NSString stringWithFormat:@"{\"schema_version\":1,\"namespace\":\"org.example.NativeMenuTests\",\"title\":\"Test\",\"tabs\":[{\"id\":\"one\",\"title\":\"One\",\"items\":[%@]}]}", item];
}
- (NMKMenuController *)menuFromString:(NSString *)json error:(NSError **)error {
    return [[NMKMenuController alloc] initWithConfigurationData:[json dataUsingEncoding:NSUTF8StringEncoding]
        changeHandler:^BOOL(NSString *identifier, id value, NSError **changeError) { return NO; } error:error];
}
- (NSMutableDictionary *)configurationWithItems:(NSArray *)items {
    return [@{@"schema_version": @1,
              @"namespace": [@"org.example.NMKTests." stringByAppendingString:NSUUID.UUID.UUIDString],
              @"title": @"Test", @"tabs": @[@{@"id": @"one", @"title": @"One", @"items": items}]} mutableCopy];
}
- (NMKMenuController *)menuWithConfiguration:(NSDictionary *)config handler:(NMKChangeHandler)handler error:(NSError **)error {
    NSData *data = [NSJSONSerialization dataWithJSONObject:config options:0 error:error];
    return [[NMKMenuController alloc] initWithConfigurationData:data changeHandler:handler error:error];
}
- (void)removePreferences:(NSDictionary *)config {
    [NSUserDefaults.standardUserDefaults removeObjectForKey:[config[@"namespace"] stringByAppendingString:@".schema1.values"]];
}
- (void)testValidToggleAndValuesAreImmutableSnapshots {
    [self onMain:^{
        NSError *error = nil;
        NMKMenuController *menu = [self menuFromString:[self configWithItem:@"{\"id\":\"switchA\",\"title\":\"Switch\",\"type\":\"toggle\",\"default\":true}"] error:&error];
        XCTAssertNotNil(menu); XCTAssertNil(error);
        XCTAssertTrue([menu.currentValues[@"switchA"] isKindOfClass:NSNumber.class]);
        NSMutableDictionary *snapshot = [menu.currentValues mutableCopy];
        snapshot[@"switchA"] = @(![menu.currentValues[@"switchA"] boolValue]);
        XCTAssertNotEqualObjects(snapshot, menu.currentValues);
    }];
}
- (void)testDuplicateEscapedKeyIsRejected {
    [self onMain:^{
        NSError *error = nil;
        NSString *item = @"{\"id\":\"x\",\"\\u0069d\":\"y\",\"title\":\"Switch\",\"type\":\"toggle\",\"default\":true}";
        XCTAssertNil([self menuFromString:[self configWithItem:item] error:&error]);
        XCTAssertEqual(error.code, 2);
    }];
}
- (void)testBooleanIsNotSliderNumber {
    [self onMain:^{
        NSError *error = nil;
        NSString *item = @"{\"id\":\"level\",\"title\":\"Level\",\"type\":\"slider\",\"min\":0,\"max\":10,\"default\":true}";
        XCTAssertNil([self menuFromString:[self configWithItem:item] error:&error]);
        XCTAssertEqual(error.code, 3);
    }];
}
- (void)testCollapsedFloat32RangeIsRejected {
    [self onMain:^{
        NSError *error = nil;
        NSString *item = @"{\"id\":\"level\",\"title\":\"Level\",\"type\":\"slider\",\"min\":1,\"max\":1.000000001,\"default\":1}";
        XCTAssertNil([self menuFromString:[self configWithItem:item] error:&error]);
        XCTAssertEqual(error.code, 3);
    }];
}
- (void)testDuplicateIDsAcrossTabsAreRejected {
    [self onMain:^{
        NSError *error = nil;
        NSString *json = @"{\"schema_version\":1,\"namespace\":\"org.example.NativeMenuTests\",\"title\":\"Test\",\"tabs\":[{\"id\":\"one\",\"title\":\"One\",\"items\":[{\"id\":\"same\",\"title\":\"A\",\"type\":\"action\"}]},{\"id\":\"two\",\"title\":\"Two\",\"items\":[{\"id\":\"same\",\"title\":\"B\",\"type\":\"action\"}]}]}";
        XCTAssertNil([self menuFromString:json error:&error]); XCTAssertEqual(error.code, 3);
    }];
}
- (void)testInstallRequiresVisibleHost {
    [self onMain:^{
        NSError *error = nil;
        NMKMenuController *menu = [self menuFromString:[self configWithItem:@"{\"id\":\"help\",\"title\":\"Help\",\"type\":\"action\"}"] error:&error];
        XCTAssertNotNil(menu);
        XCTAssertFalse([menu installInHostViewController:[[UIViewController alloc] init] error:&error]);
        XCTAssertEqual(error.code, 4);
    }];
}

- (void)testAppearanceDefaultsAndStrictBounds {
    [self onMain:^{
        NSMutableDictionary *config = [self configurationWithItems:@[@{@"id": @"help", @"title": @"Help", @"type": @"action"}]];
        NMKChangeHandler handler = ^BOOL(NSString *identifier, id value, NSError **error) { return YES; };
        NMKMenuController *defaultMenu = [self menuWithConfiguration:config handler:handler error:nil];
        XCTAssertNotNil(defaultMenu);
        XCTAssertEqualObjects([defaultMenu valueForKey:@"appearance"][@"bubble_size"], @48);
        config[@"appearance"] = @{@"style": @"compact-dark", @"accent_color": @"#aAbb01", @"panel_width": @260,
                                   @"panel_height": @800, @"font_size": @24, @"bubble_size": @80};
        XCTAssertNotNil([self menuWithConfiguration:config handler:handler error:nil]);
        config[@"appearance"] = @{@"style": @"primary-study", @"font_size": @12};
        XCTAssertNotNil([self menuWithConfiguration:config handler:handler error:nil]);
        for (NSDictionary *invalid in @[@{@"style": @"unknown"}, @{@"accent_color": @"#12ZZ00"}, @{@"font_size": @YES},
                                        @{@"bubble_size": @39}, @{@"panel_width": @601}, @{@"unknown": @1},
                                        @{@"style": @"primary-study", @"panel_width": @420},
                                        @{@"style": @"primary-study", @"panel_height": @365}]) {
            config[@"appearance"] = invalid;
            XCTAssertNil([self menuWithConfiguration:config handler:handler error:nil]);
        }
    }];
}

- (void)testTextUsesUTF16LengthAndRejectsControlsWithoutTrimming {
    [self onMain:^{
        NMKChangeHandler handler = ^BOOL(NSString *identifier, id value, NSError **error) { return YES; };
        NSMutableDictionary *item = [@{@"id": @"caption", @"title": @"Caption", @"type": @"text", @"max_length": @2, @"default": @"😀"} mutableCopy];
        NSMutableDictionary *config = [self configurationWithItems:@[item]];
        XCTAssertNotNil([self menuWithConfiguration:config handler:handler error:nil]);
        item[@"max_length"] = @1; XCTAssertNil([self menuWithConfiguration:config handler:handler error:nil]);
        item[@"max_length"] = @32; item[@"default"] = @"  text  ";
        NMKMenuController *menu = [self menuWithConfiguration:config handler:handler error:nil];
        XCTAssertEqualObjects(menu.currentValues[@"caption"], @"  text  ");
        for (NSString *bad in @[@"a\nb", @"a\rb", @"a\tb", @"a\u0085b", @"a\u2028b", @"a\u2029b"]) {
            item[@"default"] = bad; XCTAssertNil([self menuWithConfiguration:config handler:handler error:nil]);
        }
        item[@"default"] = @""; XCTAssertNotNil([self menuWithConfiguration:config handler:handler error:nil]);
    }];
}

- (void)testAcceptedTextPersistsExactlyAndDeclinedTextRollsBack {
    [self onMain:^{
        NSMutableDictionary *config = [self configurationWithItems:@[@{@"id": @"caption", @"title": @"Caption", @"type": @"text",
                                                                      @"max_length": @24, @"default": @"initial"}]];
        __block BOOL accept = YES; __block NSUInteger calls = 0;
        NMKMenuController *menu = [self menuWithConfiguration:config handler:^BOOL(NSString *identifier, id value, NSError **error) {
            calls++; return accept;
        } error:nil];
        XCTAssertTrue([menu applyValue:@"  accepted  " forIdentifier:@"caption"]);
        XCTAssertEqualObjects(menu.currentValues[@"caption"], @"  accepted  ");
        accept = NO;
        XCTAssertFalse([menu applyValue:@"declined" forIdentifier:@"caption"]);
        XCTAssertEqualObjects(menu.currentValues[@"caption"], @"  accepted  ");
        XCTAssertFalse([menu applyValue:@"invalid\ntext" forIdentifier:@"caption"]);
        XCTAssertEqual(calls, (NSUInteger)2);
        NMKMenuController *reloaded = [self menuWithConfiguration:config handler:^BOOL(NSString *identifier, id value, NSError **error) {
            XCTFail(@"Reading saved state must not activate a host feature."); return NO;
        } error:nil];
        XCTAssertEqualObjects(reloaded.currentValues[@"caption"], @"  accepted  ");
        [self removePreferences:config];
    }];
}

- (void)testDisabledControlsNeverCallHostAndReasonRequiresDisabledState {
    [self onMain:^{
        NSMutableDictionary *item = [@{@"id": @"feature", @"title": @"Feature", @"type": @"toggle", @"default": @NO,
                                       @"enabled": @NO, @"disabled_reason": @"Adapter not available"} mutableCopy];
        NSMutableDictionary *config = [self configurationWithItems:@[item]];
        __block NSUInteger calls = 0;
        NMKChangeHandler handler = ^BOOL(NSString *identifier, id value, NSError **error) { calls++; return YES; };
        NMKMenuController *menu = [self menuWithConfiguration:config handler:handler error:nil];
        XCTAssertNotNil(menu); XCTAssertFalse([menu applyValue:@YES forIdentifier:@"feature"]);
        XCTAssertEqual(calls, (NSUInteger)0); XCTAssertEqualObjects(menu.currentValues[@"feature"], @NO);
        item[@"enabled"] = @YES; XCTAssertNil([self menuWithConfiguration:config handler:handler error:nil]);
        item[@"enabled"] = @NO; item[@"disabled_reason"] = @"   "; XCTAssertNil([self menuWithConfiguration:config handler:handler error:nil]);
        [item removeObjectForKey:@"disabled_reason"]; XCTAssertNotNil([self menuWithConfiguration:config handler:handler error:nil]);
        item[@"enabled"] = @0; XCTAssertNil([self menuWithConfiguration:config handler:handler error:nil]);
    }];
}

- (void)testChoiceHas256OptionsAndRetainsOriginalIndexContract {
    [self onMain:^{
        NSMutableArray *options = [NSMutableArray array];
        for (NSUInteger i = 0; i < 256; i++) [options addObject:[NSString stringWithFormat:@"Option %lu", (unsigned long)i]];
        NSMutableDictionary *item = [@{@"id": @"choice", @"title": @"Choice", @"type": @"choice", @"default": @0, @"options": options} mutableCopy];
        NSMutableDictionary *config = [self configurationWithItems:@[item]];
        __block id observed = nil;
        NMKChangeHandler handler = ^BOOL(NSString *identifier, id value, NSError **error) { observed = value; return YES; };
        NMKMenuController *menu = [self menuWithConfiguration:config handler:handler error:nil];
        XCTAssertNotNil(menu); XCTAssertTrue([menu applyValue:@255 forIdentifier:@"choice"]);
        XCTAssertEqualObjects(observed, @255); XCTAssertEqualObjects(menu.currentValues[@"choice"], @255);
        XCTAssertFalse([menu applyValue:@256 forIdentifier:@"choice"]);
        [options addObject:@"Option 256"]; XCTAssertNil([self menuWithConfiguration:config handler:handler error:nil]);
        [self removePreferences:config];
    }];
}

- (void)testPublicValidationDoesNotReadOrWritePreferencesOrCallHost {
    [self onMain:^{
        NSDictionary *config = [self configurationWithItems:@[@{@"id": @"flag", @"title": @"Flag", @"type": @"toggle", @"default": @NO}]];
        NSString *key = [config[@"namespace"] stringByAppendingString:@".schema1.values"];
        NSDictionary *sentinel = @{@"flag": @YES};
        [NSUserDefaults.standardUserDefaults setObject:sentinel forKey:key];
        NSData *data = [NSJSONSerialization dataWithJSONObject:config options:0 error:nil];
        NSDictionary *validated = [NMKMenuController validatedConfigurationFromData:data error:nil];
        XCTAssertEqualObjects(validated, config);
        XCTAssertEqualObjects([NSUserDefaults.standardUserDefaults objectForKey:key], sentinel);
        [self removePreferences:config];
    }];
}

- (void)testSearchPickerPreservesOriginalOptionIndices {
    [self onMain:^{
        Class pickerClass = NSClassFromString(@"NMKChoicePickerController");
        XCTAssertNotNil(pickerClass);
        UITableViewController *picker = [[pickerClass alloc] initWithStyle:UITableViewStyleInsetGrouped];
        [picker setValue:@[@"Alpha", @"Café", @"Beta", @"CAFE"] forKey:@"options"];
        [picker setValue:@1 forKey:@"selectedIndex"];
        [picker setValue:[UIFont systemFontOfSize:17] forKey:@"optionFont"];
        __block NSUInteger chosen = NSNotFound;
        [picker setValue:[^(NSUInteger index) { chosen = index; } copy] forKey:@"onSelection"];
        [picker loadViewIfNeeded];
        UISearchController *search = [picker valueForKey:@"search"];
        search.searchBar.text = @"cafe";
        [(id<UISearchResultsUpdating>)picker updateSearchResultsForSearchController:search];
        XCTAssertEqualObjects([picker valueForKey:@"filteredIndices"], (@[@1, @3]));
        [picker.tableView.delegate tableView:picker.tableView didSelectRowAtIndexPath:[NSIndexPath indexPathForRow:1 inSection:0]];
        XCTAssertEqual(chosen, (NSUInteger)3);
        search.searchBar.text = @"no match";
        [(id<UISearchResultsUpdating>)picker updateSearchResultsForSearchController:search];
        XCTAssertEqual([[picker valueForKey:@"filteredIndices"] count], (NSUInteger)0);
    }];
}

- (void)testLegacyHostKeepsTabAndScrollSessionState {
    __block BOOL eligible = NO;
    [self onMain:^{
        UIApplication *application = UIApplication.sharedApplication;
        eligible = application.applicationState == UIApplicationStateActive && application.connectedScenes.count == 0;
    }];
    XCTSkipIf(!eligible, @"Requires an active legacy test host; scene-specific UI tests remain separate.");
    [self onMain:^{
        NSMutableArray *first = [NSMutableArray array], *second = [NSMutableArray array];
        for (NSUInteger index = 0; index < 20; index++) {
            [first addObject:@{@"id": [NSString stringWithFormat:@"first%lu", (unsigned long)index], @"title": @"First row", @"type": @"action"}];
            [second addObject:@{@"id": [NSString stringWithFormat:@"second%lu", (unsigned long)index], @"title": @"Second row", @"type": @"action"}];
        }
        NSMutableDictionary *config = [self configurationWithItems:first];
        config[@"tabs"] = @[@{@"id": @"one", @"title": @"One", @"items": first}, @{@"id": @"two", @"title": @"Two", @"items": second}];
        UIWindow *previousKey = nil;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        for (UIWindow *candidate in UIApplication.sharedApplication.windows) if (candidate.isKeyWindow) previousKey = candidate;
#pragma clang diagnostic pop
        UIWindow *window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
        UIViewController *host = [[UIViewController alloc] init]; window.rootViewController = host;
        [window makeKeyAndVisible]; [host.view layoutIfNeeded];
        NMKMenuController *menu = [self menuWithConfiguration:config handler:^BOOL(NSString *identifier, id value, NSError **error) { return NO; } error:nil];
        XCTAssertTrue([menu installInHostViewController:host error:nil]);
        [menu togglePanel]; [host.view layoutIfNeeded];
        UIScrollView *body = [menu valueForKey:@"bodyScroll"];
        UIStackView *tabs = [menu valueForKey:@"tabStack"];
        body.contentOffset = CGPointMake(0, 60);
        [(UIButton *)tabs.arrangedSubviews[1] sendActionsForControlEvents:UIControlEventTouchUpInside];
        body.contentOffset = CGPointMake(0, 100);
        [(UIButton *)tabs.arrangedSubviews[0] sendActionsForControlEvents:UIControlEventTouchUpInside];
        XCTAssertEqualWithAccuracy(body.contentOffset.y, 60, 1);
        [(UIButton *)tabs.arrangedSubviews[1] sendActionsForControlEvents:UIControlEventTouchUpInside];
        XCTAssertEqualWithAccuracy(body.contentOffset.y, 100, 1);
        [menu closePanel]; [menu togglePanel];
        XCTAssertEqualObjects([menu valueForKey:@"selectedTab"], @1);
        XCTAssertEqualWithAccuracy(body.contentOffset.y, 100, 1);
        XCTAssertTrue([menu uninstallWithError:nil]); window.hidden = YES; [previousKey makeKeyWindow];
    }];
}

- (void)testVisibleLegacyHostInstallsOnlyInActiveLegacyApp {
    __block BOOL eligible = NO;
    [self onMain:^{
        UIApplication *app = UIApplication.sharedApplication;
        eligible = app.applicationState == UIApplicationStateActive && app.connectedScenes.count == 0;
    }];
    XCTSkipIf(!eligible, @"Run with an active test host that uses the legacy app lifecycle.");
    [self onMain:^{
        UIApplication *app = UIApplication.sharedApplication;
        UIWindow *previousKey = nil;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        for (UIWindow *candidate in app.windows) if (candidate.isKeyWindow) previousKey = candidate;
#pragma clang diagnostic pop
        UIWindow *window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
        UIViewController *host = [[UIViewController alloc] init];
        window.rootViewController = host;
        [window makeKeyAndVisible]; [host.view layoutIfNeeded];
        NSError *error = nil;
        NMKMenuController *menu = [self menuFromString:[self configWithItem:@"{\"id\":\"help\",\"title\":\"Help\",\"type\":\"action\"}"] error:&error];
        XCTAssertNotNil(menu); XCTAssertNil(window.windowScene);
        XCTAssertTrue([menu installInHostViewController:host error:&error]);
        XCTAssertNil(error); XCTAssertTrue([menu uninstallWithError:&error]);
        window.hidden = YES;
        XCTAssertFalse([menu installInHostViewController:host error:&error]);
        XCTAssertEqual(error.code, 4);
        [previousKey makeKeyWindow];
    }];
}
@end
