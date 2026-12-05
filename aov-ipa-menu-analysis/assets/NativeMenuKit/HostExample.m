// Example integration for an app you build. Add these sources to its app target.
// Generated kits use menu.json. Rename menu.example.json when copying manually.
#import "NMKMenuController.h"

@interface NMKDemoViewController : UIViewController
@property (nonatomic, strong) NMKMenuController *menu;
@end

@implementation NMKDemoViewController
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    if (self.menu) return;
    NSURL *url = [NSBundle.mainBundle URLForResource:@"menu" withExtension:@"json"];
    NSError *error = nil;
    NSData *data = url ? [NSData dataWithContentsOfURL:url options:0 error:&error] : nil;
    if (!data) { [self showMenuError:error.localizedDescription ?: @"Bundle is missing menu.json"]; return; }
    __weak typeof(self) weakSelf = self;
    NMKMenuController *menu = [[NMKMenuController alloc] initWithConfigurationData:data changeHandler:
        ^BOOL(NSString *identifier, id value, NSError **handlerError) {
            typeof(self) strongSelf = weakSelf;
            if (!strongSelf) return NO;
            // The demo handles only one setting and one action; unsupported IDs
            // fail visibly. Add host-owned adapters for other controls.
            if ([identifier isEqualToString:@"theme"] && [value isKindOfClass:NSNumber.class]) {
                NSInteger theme = [value integerValue];
                strongSelf.overrideUserInterfaceStyle = theme == 1 ? UIUserInterfaceStyleLight :
                    theme == 2 ? UIUserInterfaceStyleDark : UIUserInterfaceStyleUnspecified;
                return YES;
            }
            if ([identifier isEqualToString:@"showHelp"] && value == nil) {
                if (strongSelf.presentedViewController) return NO;
                UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"Menu demo"
                    message:@"Controls call host adapters. Adding a label does not implement a feature."
                    preferredStyle:UIAlertControllerStyleAlert];
                [alert addAction:[UIAlertAction actionWithTitle:@"OK" style:UIAlertActionStyleDefault handler:nil]];
                [strongSelf presentViewController:alert animated:YES completion:nil];
                return YES;
            }
            if (handlerError) *handlerError = [NSError errorWithDomain:@"DemoHost" code:1
                userInfo:@{NSLocalizedDescriptionKey: @"This sample control has no host adapter yet."}];
            return NO;
        } error:&error];
    if (!menu) { [self showMenuError:error.localizedDescription]; return; }
    // Initialization never applies stored state implicitly. Synchronize only the
    // settings this demo actually owns, before installing the controls.
    NSInteger theme = [menu.currentValues[@"theme"] integerValue];
    self.overrideUserInterfaceStyle = theme == 1 ? UIUserInterfaceStyleLight :
        theme == 2 ? UIUserInterfaceStyleDark : UIUserInterfaceStyleUnspecified;
    if (![menu installInHostViewController:self error:&error]) { [self showMenuError:error.localizedDescription]; return; }
    self.menu = menu; // Retain for this host's lifetime; one instance per scene host.
}

- (void)showMenuError:(NSString *)message {
    UILabel *label = [[UILabel alloc] initWithFrame:self.view.bounds];
    label.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    label.numberOfLines = 0; label.textAlignment = NSTextAlignmentCenter;
    label.text = message ?: @"Menu setup failed"; label.textColor = UIColor.systemRedColor;
    [self.view addSubview:label];
}

// Call from your host lifecycle before replacing this controller/closing scene:
- (void)removeMenu {
    NSError *error = nil;
    if ([self.menu uninstallWithError:&error]) self.menu = nil;
    else [self showMenuError:error.localizedDescription];
}
@end
