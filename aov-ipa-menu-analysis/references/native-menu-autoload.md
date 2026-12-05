# Framework tự khởi tạo menu UIKit

Đường này bổ sung entry point thực tế cho module `NativeMenuKit.framework`.
`NMKAutoLoader.m` được compile cùng core; khi framework được loader của app nạp,
constructor đưa bootstrap về main queue và gắn menu vào host UIKit đủ điều kiện.
Nó không gọi class/selector nội bộ của IPA, không thay root controller, swizzle,
hook gameplay, xử lý license, credential hoặc kết nối mạng.

## Bốn control có adapter hiển thị cụ thể

Dùng `assets/NativeMenuKit/menu.embedded-example.json` làm `menu.json` trong bundle
framework. Namespace preference là `org.example.NativeMenuEmbedded`.

| ID | Type | Adapter được viết trong source |
|---|---|---|
| `theme` | choice: Host default/Light/Dark | Đổi `overrideUserInterfaceStyle` của host; choice 0 dùng style trước khi module gắn |
| `gridVisible` | toggle | Hiện/ẩn view lưới do module sở hữu |
| `gridOpacity` | slider 0.05–0.8 | Đổi alpha của view lưới |
| `showModuleInfo` | action | Hiện UIAlertController thông tin module |

Đây là logic riêng của module mới, không phải logic game hoặc các feature trong
menu lịch sử. Lưới vẽ mỗi 32 points, không nhận touch/accessibility focus, được
thêm trước overlay menu để không che bubble. Hình thức theme chỉ tác động view
UIKit hỗ trợ appearance; renderer Metal/Unity tự vẽ không bắt buộc đổi màu theo
UIUserInterfaceStyle. Action từ chối khi host đã trình bày dialog khác.

Nhận control khác qua JSON vẫn cần viết adapter tương ứng. Không coi tên item
mới là implementation. Adapter kiểm loại/range của giá trị; khi từ chối, core
giữ state cũ và hiển thị lỗi. State khởi động được áp sau khi tạo adapter/grid;
nếu một state không áp được, session gỡ các view của mình và khôi phục style.

## Entry point và host selection

```text
dyld nạp framework
  → constructor: dispatch_async(main queue)
  → manager lưu suốt lifetime module, đăng ký notification công khai
  → lấy menu.json từ NSBundle bundleForClass:NMKMenuController
  → tìm normal-level window nhìn thấy được và root controller đã có view/window
  → tạo session riêng cho từng window
  → phục hồi state bằng adapter
  → NMKMenuController.installInHostViewController:error:
```

Constructor không đụng UIKit trên thread loader. Manager dùng
`NSMapTable` weak-window → strong-session; session giữ host/window weak, giữ menu
và grid riêng strong. Khi window ẩn, đổi root hoặc scene disconnect, lần reconcile
gỡ session cũ. Cleanup chỉ khôi phục style gốc nếu style hiện tại vẫn bằng style
module đặt cuối cùng, tránh ghi đè thay đổi sau đó của app.

Các event: `UIApplicationDidBecomeActiveNotification`,
`UIWindowDidBecomeVisibleNotification`, `UIWindowDidBecomeHiddenNotification`,
`UISceneDidActivateNotification`, `UISceneDidDisconnectNotification`. Mỗi event
được coalesce bằng generation token và mở một cửa sổ kiểm hữu hạn tại 0, 0.25,
0.75, 1.5, 3, 6 giây. Các callback từ generation cũ bỏ qua. Không có timer poll
vĩnh viễn; một event lifecycle mới có thể bắt đầu cửa sổ hữu hạn mới.

Hai lifecycle được xử lý khác nhau:

- **Scene-based:** chỉ enumerate windows của UIWindowScene foreground active;
  không mượn window thuộc scene khác hoặc chọn global `firstObject`.
- **Legacy:** chỉ khi app active và không có connected scene, enumerate
  `UIApplication.windows`, lọc mọi window visible/alpha > 0.01/normal level và root
  đã gắn view. Đây là fallback API công khai đã deprecated trên iOS mới, được cô
  lập đúng trường hợp app không có scene; không chọn `firstObject` mặc định.

Kiểm trực tiếp `Info.plist` cả ba IPA unique A/B/primary trong lần nghiên cứu này
cho thấy không có `UIApplicationSceneManifest`, `MinimumOSVersion` khai báo 10.0.
Vì vậy chỉ hỗ trợ scene sẽ có nguy cơ không tìm được host trong các app legacy.
Sự thiếu manifest là bằng chứng đóng gói, chưa phải quan sát lifecycle runtime.
Module vẫn yêu cầu iOS 13+, không tự hạ minimum OS hoặc sửa khai báo của app.

## Đóng framework và kiểm tĩnh

Framework cần chứa binary đã link từ `NMKMenuController.m` + `NMKAutoLoader.m`,
`Info.plist` của framework, `menu.json` và privacy manifest. Không đưa
`HostExample.m` hoặc `NMKMenuControllerTests.m` vào framework autoload. Không đồng
thời compile core vào main executable và framework vì có thể trùng Objective-C
class. Copy source/JSON vào IPA không tự tạo load command hoặc entry point.

Nguồn config phải được validate bằng preparer trước khi compile/package. Ví dụ
từ root dự án, quote đầy đủ đường dẫn chứa khoảng trắng:

```sh
python3 -B aov-ipa-menu-analysis/scripts/prepare_native_menu.py \
  --config 'aov-ipa-menu-analysis/assets/NativeMenuKit/menu.embedded-example.json' \
  --check-only
```

Thao tác đưa framework vào archive, khai báo dependency và ký lại là bước build
riêng do công cụ tương ứng xử lý. Không gán kết quả kiểm static thành đã chạy trên
thiết bị. Cần kiểm dependency, kiến trúc, deployment target, `__mod_init_func`,
bundle resources và chữ ký của artifact thực tế, không chỉ tên file framework.

Các nguồn Apple cho cách scene quản lý UI, framework và signing:
[UIWindowScene](https://developer.apple.com/documentation/uikit/uiwindowscene?language=objc),
[Embedding Frameworks In An App](https://developer.apple.com/library/archive/technotes/tn2435/_index.html),
[Using the latest code signature format](https://developer.apple.com/documentation/xcode/using-the-latest-code-signature-format).

## Diagnostic và giới hạn

Module phát `NSLog` có prefix `[NativeMenuKit v1]`, stage và mã lỗi số:
`module_loaded`, `configuration_missing`, `install_attempt`, `installed`,
`install_failed`, `uninstall_failed`, `host_detached`. Không ghi path, định danh
thiết bị, token, nội dung app, config hoặc giá trị feature. `installed` chỉ có
nghĩa API gắn view trả thành công, chưa chứng minh bubble thực sự nhìn thấy hoặc
toàn bộ UI/adapter đã qua thử nghiệm thiết bị. Không có log cũng có thể vì chưa
thu đúng console hoặc main queue chưa chạy; không tự kết luận module chưa nạp.

Config thiếu/hỏng không thể tự chữa bằng retry; lỗi schema làm manager dừng việc
thử lại. Window chưa sẵn sàng có thể chờ trong cửa sổ 6 giây. Nếu app thay root
sau 6 giây mà không phát event lifecycle tương ứng, menu có thể cần lần active
tiếp theo; chưa có observer cho mọi thay đổi view/root của mọi app. Module không
can thiệp lifecycle nội bộ để buộc menu luôn nằm trên cùng.

Hai window dùng cùng namespace có snapshot UI riêng và preference lưu chung;
chưa có đồng bộ live giữa chúng. UIAlert/modal và host renderer đặc biệt cần thử
trên thiết bị. Grid/theme không cung cấp thuật toán, resources hoặc consumer của
menu gameplay lịch sử.

**Kiểm đã chạy:** validator config: 2 tab, 4 item, đủ toggle/slider/choice/action.
Cross-compile core và autoloader thành Mach-O object: Clang 11.1.0, SDK iPhoneOS
16.5, `-target arm64-apple-ios13.0 -fobjc-arc -fblocks -O2 -Wall -Wextra`, exit 0,
không warning. Compiler check này chưa link/chạy iOS; báo cáo build framework/IPA
là bằng chứng riêng. Bảy XCTest native (gồm ca legacy có gate) chưa chạy; Simulator,
iPhone, menu xuất hiện và kết quả chạm từng control còn cần thử thực tế.
