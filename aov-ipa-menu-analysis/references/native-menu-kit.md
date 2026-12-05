# NativeMenuKit — tạo menu UIKit nguyên gốc, cấu hình được

Đây là implementation mới trong `assets/NativeMenuKit/`, không phải mã nguồn
khôi phục từ `AWSCognito`/`AWSS3`, không phải các framework đã được cắt rời và
không chứa logic gameplay của chúng. Các mẫu nghiên cứu cung cấp mô hình kiến
trúc UI → cấu hình → consumer; kit thực hiện lại phần UI/cấu hình bằng API UIKit.

## Chọn kiểu menu và phạm vi tái sử dụng

| Phương án | Khi phù hợp | Ràng buộc |
|---|---|---|
| UIKit bubble + panel | App có host UIViewController; cần switch/slider/choice/action, safe area, accessibility | Host cung cấp lifecycle và adapter cho từng chức năng |
| ImGui/Metal | App đã có renderer, input routing và render loop phù hợp | Cần backend, device/command queue, frame timing và lifecycle GPU; không thể thay bằng việc đổi tên framework |

Kit chọn UIKit vì có thể tích hợp rõ ràng vào app tự build mà không phụ thuộc
địa chỉ máy, renderer hoặc SDK của một IPA cụ thể. Nó không thực hiện backend
ImGui/Metal. Tương đồng kiến trúc không chứng minh giống pixel hoặc hành vi của
menu được phân tích.

```mermaid
flowchart LR
    J[menu.json] --> V[Validate schema]
    V --> C[Controller per host scene]
    C --> U[Bubble / tabs / controls]
    P[Validated defaults/preferences] --> U
    U --> H[Host change handler]
    H -->|accept| S[Update local values + preferences]
    H -->|decline| R[Restore control + show error]
    H --> F[Host-owned feature adapter]
```

## Tệp và hợp đồng API

- `NMKMenuController.h/.m`: parser, preference state và UIKit overlay.
- `menu.example.json`: năm tab minh họa về hiển thị, âm thanh, layout, preview,
  công cụ; các nhãn này không tự có implementation phía app.
- `HostExample.m`: host mẫu, chỉ triển khai adapter đổi theme và mở help; các
  control khác trả lỗi rõ. Khi sinh kit, cấu hình bundle có tên `menu.json`.
- `NMKMenuControllerTests.m`: bảy XCTest cho parser/API, chỉ thêm vào unit-test
  target. Chưa compile/chạy trên môi trường Linux hiện tại.
- `PrivacyInfo.xcprivacy`: khai báo UserDefaults cho cấu hình chỉ app đọc/ghi.
- `NMKAutoLoader.m` và `menu.embedded-example.json`: entry point tùy chọn cho
  framework tự gắn menu bằng lifecycle UIKit công khai, có bốn adapter hiển thị
  thật. Đọc [hướng dẫn autoload](native-menu-autoload.md) cho đường framework;
  không thêm autoloader vào host đã chủ động gọi install.

Yêu cầu: ARC, iOS 13+, Foundation/UIKit/CoreFoundation. Core không có constructor
tự chạy; autoloader là source tùy chọn riêng. Không có thư viện ngoài, mạng,
hook gameplay, định danh thiết bị hoặc credential.

```objc
NSError *error = nil;
NMKMenuController *menu = [[NMKMenuController alloc]
    initWithConfigurationData:data
    changeHandler:^BOOL(NSString *identifier, id value, NSError **changeError) {
        // value == nil: action. Trả YES khi host đã chấp nhận thao tác.
        // Trả NO và đặt lỗi nếu chưa hỗ trợ hoặc không chấp nhận.
        return [featureAdapter applyIdentifier:identifier value:value error:changeError];
    }
    error:&error];
// Đồng bộ menu.currentValues vào adapter trước nếu app cần state ban đầu.
// host phải hiển thị trong scene active, hoặc active legacy app không có scene.
if (menu && [menu installInHostViewController:host error:&error]) {
    self.menu = menu; // giữ strong reference, mỗi scene host một instance
}
```

`featureAdapter` ở đoạn trên là điểm nối do app cung cấp, không phải class đi
kèm kit. `HostExample.m` là ví dụ có code cụ thể. Tất cả API và callback chạy trên
main thread. Không gọi install/uninstall từ trong callback đang xử lý; nếu thao
tác cần chạy nền, adapter quản lý queue và cập nhật UI trở lại main thread.

Callback là đồng bộ. `YES` nghĩa host chấp nhận, không chứng minh một tác vụ
asynchronous đã hoàn tất. Adapter nên kiểm tra điều kiện trước khi tạo side
effect và không đổi app rồi trả `NO`. Không persist action. Khởi tạo không gọi
adapter để tránh tự thực hiện chức năng khi chỉ đang đọc cấu hình.

## Schema cấu hình phiên bản 1

Parser từ chối JSON key trùng (kể cả key viết bằng Unicode escape tương đương),
UTF-8 không hợp lệ, nesting trên 32 mức, tệp trên 1 MiB và field không biết.
Schema không cho phép URL/script/địa chỉ máy hoặc selector để chạy động.

| Cấp | Field | Kiểm tra |
|---|---|---|
| Root | `schema_version` | Số nguyên `1`, không phải boolean |
| Root | `namespace` | 3–128 ASCII ký tự, bắt đầu bằng chữ, chỉ chữ/số/`_.-`, có dấu `.` |
| Root | `title` | 1–100 đơn vị UTF-16, không chỉ whitespace |
| Root | `tabs` | 1–8 tab |
| Tab | `id`, `title`, `items` | ID unique trong tabs; 1–40 item/tab, tối đa 128 toàn menu |
| Item | `id`, `title`, `type` | ID unique toàn bộ items; type nằm trong bốn loại dưới |

ID tab/item: 1–64 ký tự ASCII, bắt đầu bằng chữ, phần còn lại chỉ chữ/số/`_.-`.
Namespace tab và item là hai nhóm riêng. Title tab/item cùng quy tắc với title
root. Field bắt buộc không được bỏ qua; unknown field bị từ chối để lộ lỗi gõ.

| Type | Field bổ sung | State |
|---|---|---|
| `toggle` | `default` boolean thật | `NSNumber` boolean |
| `slider` | `min`, `max`, `default` số hữu hạn; min < max; default trong khoảng | `NSNumber` số, không nhận bool |
| `choice` | `options` 2–8 chuỗi unique, mỗi chuỗi có quy tắc title; `default` index nguyên trong mảng | Index nguyên zero-based |
| `action` | Không có default/min/max/options | Không lưu state; callback nhận nil |

Slider dùng `UISlider` với số float32: trị tuyệt đối min/max không vượt `FLT_MAX`
và hai endpoint sau khi chuyển float32 phải vẫn phân biệt được. Khoảng cực hẹp
co về cùng float bị từ chối. Không có field `step` trong schema 1; không hứa về
độ chính xác số thập phân tùy ý. Slider commit khi kết thúc tương tác, tránh gọi
adapter liên tục mỗi khung hình. Choice là nút quay vòng lựa chọn để tên dài vẫn
đọc được trên panel hẹp; không phải picker đầy đủ của IPA lịch sử.

Đổi nhãn, thứ tự tab, thêm item hoặc thay range bằng cấu hình. Mọi ID chức năng
mới vẫn cần adapter mới ở app. Không dùng tên label làm định danh lưu state.

## State và lifecycle

State lưu trong một dictionary UserDefaults dưới key
`<namespace>.schema1.values`. Chỉ các item không phải action mới có state.
Giá trị đã lưu sai type/range hoặc choice index không còn hợp lệ được thay bằng
default trong state hiệu lực; dictionary được ghi lại khi có thay đổi state được
host chấp nhận. Không đọc hoặc ghi key cấu hình của các IPA nghiên cứu.

Không đổi ý nghĩa ID đã phát hành một cách âm thầm. Đổi kiểu item, ý nghĩa index
choice hoặc sắp lại options có thể khiến state cũ mang ý nghĩa mới: dùng namespace
phiên bản mới hoặc migration rõ trong app. Không lưu token, key, nội dung clipboard
hoặc dữ liệu cá nhân. Apple mô tả UserDefaults dành cho cấu hình không nhạy cảm.
[Tài liệu UserDefaults](https://developer.apple.com/documentation/foundation/userdefaults)

Host chọn UIViewController thực tế, cài sau khi nó có normal-level window nhìn
thấy được, alpha > 0.01. Với scene lifecycle, scene phải foreground active. Với
legacy lifecycle, window không có scene chỉ được chấp nhận khi app active và
`connectedScenes.count == 0`. Core không tự tìm host, không lấy
`UIApplication.windows.firstObject`, không dùng timer đoán UI đã sẵn sàng và không
tự retry. Nếu scene còn chuyển trạng thái, host có thể thử lại khi nhận scene
active; xử lý lỗi install thay vì bỏ qua nó. Autoloader tùy chọn có cơ chế tìm
host và settlement hữu hạn riêng, được mô tả ở tài liệu của nó.
Đây phù hợp với vai trò quản lý UI của
[UIWindowScene](https://developer.apple.com/documentation/uikit/uiwindowscene?language=objc).

Overlay gắn trực tiếp vào host view; chỉ bubble/panel nhận touch, vùng còn lại
trả sự kiện về host. Panel có tab scroll ngang và body scroll dọc; vị trí bubble
được clamp lại khi pan/đổi safe area. Khung được bố trí từ safeAreaInsets theo
[hướng dẫn safe area](https://developer.apple.com/documentation/uikit/positioning-content-relative-to-the-safe-area).
Kit không tạo window mới, đổi key window hoặc che modal do host trình bày.

Khi đóng scene/thay host, gọi `uninstallWithError:` trên main thread. Thao tác này
gỡ view của menu, không xóa preference hoặc tự hoàn tác feature của app. Host tự
quản lý state của mình. Deallocation có cleanup view để không bỏ lại panel chết,
nhưng vẫn nên uninstall chủ động. Với nhiều scene dùng cùng namespace, preference
lưu chung còn snapshot UI riêng: kit chưa tự đồng bộ live giữa các scene. Host
cần phối hợp state hoặc dùng namespace theo scene nếu muốn tách state.

## Tích hợp vào app và xuất IPA

Đường tích hợp dễ kiểm chứng là build từ app source:

1. Thêm riêng `NMKMenuController.h` và `NMKMenuController.m` vào app target trên Xcode, bật ARC, deployment target iOS 13+.
   Không thêm toàn bộ `*.m`: `NMKDemoApp.m` có `main` riêng, chỉ thuộc app thử;
   `NMKAutoLoader.m` là entry point opt-in cho framework, không dùng cùng explicit host install.
   `NMKMenuControllerTests.m` chỉ thuộc unit-test target, không thuộc app target.
2. Thêm cấu hình với tên `menu.json` vào Copy Bundle Resources. Dùng host thật
   của app hoặc tham khảo `HostExample.m`; không thay root controller đang có
   nếu app còn logic/lifecycle cần giữ.
3. Gộp mục UserDefaults trong `PrivacyInfo.xcprivacy` vào privacy manifest hiện
   có; không thay manifest của app. Lý do `CA92.1` tương ứng dữ liệu chỉ app truy
   cập trong mẫu này, không mặc định phù hợp mọi SDK/app. Xem
   [các lý do API được phép](https://developer.apple.com/documentation/bundleresources/app-privacy-configuration/nsprivacyaccessedapitypes/nsprivacyaccessedapitypereasons)
   và [TN3183](https://developer.apple.com/documentation/technotes/tn3183-adding-required-reason-api-entries-to-your-privacy-manifest).
4. Kết nối adapter với chức năng app sở hữu. Build/Run Simulator, rồi thiết bị.
   Kiểm callback accepted/rejected và state khởi động trước khi xuất bản.
5. Archive/Export bằng signing/provisioning của app. Nếu tách kit thành dynamic
   framework target, app phải link đúng product, embed framework và ký nested
   code trước app. Tham khảo [Embedding Frameworks In An App](https://developer.apple.com/library/archive/technotes/tn2435/_index.html)
   và [Using the latest code signature format](https://developer.apple.com/documentation/xcode/using-the-latest-code-signature-format).

Thêm các file source hoặc JSON vào ZIP/IPA không tự compile, load code hay gọi
install. Đọc được framework không chứng minh có thể gỡ nguyên framework ấy sang
app khác: có thể còn dependency, Objective-C categories, static initialization,
global state, resources hoặc phiên bản ABI chưa resolve. Ký lại một archive cũng
không tạo adapter hoặc làm chức năng xuất hiện. Với app chỉ có binary, phải có
đường tích hợp được phép và bằng chứng riêng về loader/ABI/lifecycle; kit này
không cung cấp injector hoặc tự sửa IPA.

## Kiểm chứng và giới hạn hiện tại

Ban đầu kit được viết trên Ubuntu chưa có iOS toolchain. Lần cập nhật autoload đã
cross-compile `NMKMenuController.m` và `NMKAutoLoader.m` bằng Clang 11.1.0, SDK
iPhoneOS 16.5, target `arm64-apple-ios13.0`, ARC/blocks và `-Wall -Wextra`: cả hai
đạt, không warning. Đây là kiểm compile source thành Mach-O object; link framework,
đưa vào IPA, kiểm chữ ký và runtime là các kết quả riêng trong báo cáo build.
Không gọi compile thành công là menu đã hiện trên iPhone.

Layout/accessibility, XCTest và hành vi trên Simulator/iPhone **chưa chạy**.
XCTest chưa được compile trong lần kiểm object UIKit nêu trên. Validate JSON,
kiểm plist và Python tests của preparer không thay thế các kiểm này.

Ca cần chạy trên Xcode: bảy XCTest đi kèm; mở/lạnh/đóng app; đổi tab khi cuộn;
toggle/slider/choice/action; callback từ chối không đổi state; preference hỏng;
xoay màn hình, safe area, VoiceOver/Dynamic Type; host modal; scene disconnect và
reconnect; uninstall; hai scene cùng hoạt động. Khung có kích thước tối thiểu
thực tế cần được kiểm trên thiết bị nhỏ/split view, nhất là accessibility cỡ lớn.
Không có remote catalog, image cache, macro provider hay gameplay adapter trong
kit; bổ sung từng phần như module riêng khi app cần và có test phù hợp.

Test legacy window được gate bằng app active và không có connected scene; khi
test host dùng scenes thì phải báo skip, không gọi test legacy là pass.
Tab đang chọn và vị trí cuộn không lưu qua lần cài menu/khởi động app; đổi tab
hiện đặt lại vị trí cuộn. Đây là phần khác với state UI đã thấy trong primary/A,
không được coi kit là bản sao đầy đủ của menu lịch sử.

Nguồn Apple được tra ngày 2026-12-01; các link API/format là tài liệu hiện hành,
không phải bằng chứng kit đã chạy trên một phiên bản iOS cụ thể.
