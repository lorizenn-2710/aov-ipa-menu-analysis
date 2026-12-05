// Original standalone test host. No game code or authentication dependency.
#import <UIKit/UIKit.h>
#import <NativeMenuKit/NMKMenuController.h>

#ifndef NMK_DEMO_SCENE
#define NMK_DEMO_SCENE 0
#endif

@interface NMKDemoRootViewController : UIViewController
@end
@implementation NMKDemoRootViewController
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    UILabel *title = [[UILabel alloc] init];
    title.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle1];
    NSString *appName = [NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleDisplayName"] ?: @"Native menu";
    title.text = appName;
    title.numberOfLines = 0; title.adjustsFontForContentSizeCategory = YES;
    UILabel *instructions = [[UILabel alloc] init];
    instructions.numberOfLines = 0;
    instructions.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    instructions.adjustsFontForContentSizeCategory = YES;
    // This direct public class reference requires a real exported framework API
    // at link time. A framework built with all symbols hidden cannot satisfy it.
    instructions.accessibilityIdentifier = NSStringFromClass(NMKMenuController.class);
    instructions.text = @"Chạm nút ≡ để mở menu. Chuyển tab và thử các điều khiển đang bật. Với ô nhập chữ, nhấn Xong để áp dụng.\n\nBạn có thể kéo đầu panel để di chuyển và đóng rồi mở lại menu. Các mục bị làm mờ chưa có chức năng trong bản demo này.\n\nNếu không thấy nút ≡ hoặc một thao tác không có tác dụng, ghi lại tên bản demo và thao tác đã thử.";
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, instructions]];
    stack.axis = UILayoutConstraintAxisVertical; stack.spacing = 24;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:stack];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [stack.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:24],
        [stack.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-24],
        [stack.topAnchor constraintEqualToAnchor:safe.topAnchor constant:40],
        [stack.bottomAnchor constraintLessThanOrEqualToAnchor:safe.bottomAnchor constant:-24]
    ]];
}
@end

#if NMK_DEMO_SCENE
@interface NMKDemoSceneDelegate : UIResponder <UIWindowSceneDelegate>
@property (nonatomic, strong) UIWindow *window;
@end
@implementation NMKDemoSceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    (void)session; (void)options;
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController = [[NMKDemoRootViewController alloc] init];
    [self.window makeKeyAndVisible];
}
@end
#endif

@interface NMKDemoAppDelegate : UIResponder <UIApplicationDelegate>
@property (nonatomic, strong) UIWindow *window;
@end
@implementation NMKDemoAppDelegate
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    (void)application; (void)launchOptions;
#if !NMK_DEMO_SCENE
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = [[NMKDemoRootViewController alloc] init];
    [self.window makeKeyAndVisible];
#endif
    return YES;
}
#if NMK_DEMO_SCENE
- (UISceneConfiguration *)application:(UIApplication *)application configurationForConnectingSceneSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    (void)application; (void)options;
    UISceneConfiguration *configuration = [[UISceneConfiguration alloc] initWithName:@"NativeMenuDemoScene" sessionRole:session.role];
    configuration.delegateClass = NMKDemoSceneDelegate.class;
    return configuration;
}
#endif
@end

int main(int argc, char *argv[]) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(NMKDemoAppDelegate.class));
    }
}
