# Menu v8: control có chức năng và feature registry mở rộng

V8 tách ba lớp: giao diện nhận giá trị, registry kiểm hợp đồng kiểu và feature
source thực hiện thay đổi trên app/module. Đổi label hoặc thêm JSON không tự tạo
implementation. Có thể thêm ID riêng và viết handler mà không sửa loader.

```mermaid
flowchart LR
    M[menu.json: UI, state, appearance] --> C[Core validator + controls]
    S[Feature source: factory + typed blocks] --> R[Feature registry]
    F[features.json: declared IDs/types] --> V[Compare actual registrations]
    R --> V
    C --> V
    V --> I[Restore enabled state in menu order]
    C --> A[Apply typed value]
    A --> R
    R --> H[Module-owned views or app-owned API]
```

## Tệp và ví dụ chức năng thật

| Tệp | Vai trò |
|---|---|
| `NMKFeatureRegistry.h/.m` | Context, ownership/cleanup, typed registration, manifest/config validation và dispatch |
| `NMKDemoFeatures.m` | Factory mặc định với 12 handler có implementation |
| `features.example.json` | ID/type của đúng 12 handler mặc định |
| `menu.functional-example.json` | 5 tab, 12 control, appearance và editable text |
| `NMKCustomFeatures.example.m` | Factory khác với bốn ID hoàn toàn khác |
| `features.custom-example.json` | Metadata của bốn handler custom |
| `menu.custom-features-example.json` | Bốn control hoạt động và một control disabled chưa có adapter |
| `NMKAutoLoader.m` | Bootstrap/lifecycle dùng registry generic, không có chuỗi `if` hardcode feature ID |
| `NMKFeatureRegistryTests.m` | Tám XCTest hành vi registry; chỉ thuộc test target, chưa chạy |

Các tệp trên nằm trong `assets/NativeMenuKit/`. Chỉ compile **một** factory định
nghĩa `NMKCreateFeatureRegistry`. Không compile wildcard mọi `.m`: demo app có
`main`, XCTest thuộc test target và custom/default factory trùng tên symbol.

### Bộ mặc định: 12 control có consumer

| ID | Type | Implementation |
|---|---|---|
| `gridVisible` | toggle | Hiện/ẩn grid view của module |
| `gridOpacity` | slider | Alpha grid 0.05–0.8 |
| `gridSpacing` | slider | Khoảng lưới 8–96 points, yêu cầu redraw |
| `theme` | choice | Host default/Light/Dark bằng UIKit appearance |
| `noteText` | text | Cập nhật UILabel của module, tối đa 160 UTF-16 units |
| `noteVisible` | toggle | Hiện/ẩn note label |
| `noteTextSize` | slider | Font note 12–32 points |
| `noteColor` | choice | Label/Blue/Green/Orange |
| `counterVisible` | toggle | Hiện/ẩn counter label |
| `counterIncrement` | action | Tăng counter session, giới hạn 1.000.000 |
| `counterReset` | action | Reset counter session về 0 |
| `showModuleInfo` | action | Hiện UIAlertController thông tin khi host chưa có modal |

Các view là layer riêng, không nhận touch, nằm dưới menu. Theme ảnh hưởng UIKit;
renderer game tự vẽ có thể không đổi màu. Counter không persist vì action không
được replay lúc khởi động. Note hiển thị tối đa ba dòng trong sample; source này
không phải ứng dụng soạn thảo. Text dùng làm dữ liệu label, không được eval,
gọi selector hay mở URL.

Bộ custom không sử dụng bốn ID cũ: `badgeText`, `badgeVisible`, `badgeIncrement`,
`badgeReset` tạo label/bộ đếm riêng. Nó minh họa thêm chức năng bằng feature source
mới, không chỉnh `NMKAutoLoader.m`. Item `hostIntegrationPending` có `enabled:false`
và lý do rõ; không có handler/manifest entry cho item đó.

## Hợp đồng manifest và runtime

`features.json` chỉ có `schema_version:1` và `features`, mỗi entry chỉ có `id`,
`type`. ID dùng cùng quy tắc ASCII của menu. Type là `toggle`, `slider`, `choice`,
`action`, `text`. Không có URL/code/selector hay địa chỉ máy trong manifest.
Tối đa 128 registration/declaration, có thể là 0 cho menu chỉ chứa item disabled.

Build kiểm enabled ID/type từ config so với manifest. Sau khi module nạp, factory
đăng ký handler thực tế; registry yêu cầu manifest khớp **đúng** ID/type đã đăng
ký, không tin một JSON là bằng chứng code tồn tại. Registration trùng, type sai,
đăng ký sau validate hoặc manifest khác compiled registry bị từ chối.

Registry tái kiểm config qua
`+[NMKMenuController validatedConfigurationFromData:error:]`, parser không đọc
preference. Nó giữ bản config immutable riêng để tránh caller sửa range/type sau
validate. Bởi vậy direct source client cũng không thể đưa `NSNull` làm range rồi
gây gửi nhầm message tới dữ liệu chưa kiểm. Manifest parser chặn duplicate JSON
key kể cả key Unicode escape tương đương.

Chỉ enabled item được đưa vào tập callback. Disabled item vẫn phải đúng schema,
nhưng không cần adapter, không restore và gọi programmatic cũng bị từ chối.
Manifest mô tả handler thật, không kê thêm adapter giả cho item disabled. Một
handler đăng ký có thể không dùng trong menu hoặc có control đang disabled.

Registry kiểm giá trị trước khi gọi native block: bool thật, số slider hữu hạn
trong range, choice index nguyên còn hợp lệ, text đúng `max_length` UTF-16 và
không có control/newline bị cấm; action chỉ nhận nil. Handler còn kiểm giới hạn
nghiệp vụ của nó. Ví dụ sửa options thành năm màu không tự tạo màu thứ năm trong
sample bốn màu; handler sẽ từ chối giá trị chưa hỗ trợ.

## Tạo feature riêng

Feature factory là symbol C có tên cố định, khai báo trong registry header:

```objc
NMKFeatureRegistry *NMKCreateFeatureRegistry(NMKFeatureContext *context, NSError **error) {
    NMKFeatureRegistry *registry = [[NMKFeatureRegistry alloc] initWithContext:context];
    // Tạo state/view do feature sở hữu. State giữ context weak.
    // Đăng ký từng ID/type; phải xử lý lỗi thay vì bỏ qua duplicate/type mismatch.
    BOOL ok = [registry registerIdentifier:@"myVisible" type:@"toggle"
        handler:^BOOL(NMKFeatureContext *ctx, id value, NSError **changeError) {
            // Registry đã kiểm bool. Thực hiện API app/module được phép sửa.
            featureState.label.hidden = ![value boolValue];
            return YES;
        } error:error];
    return ok ? registry : nil;
}
```

`featureState` là state do author định nghĩa; xem custom source có implementation
đầy đủ thay vì copy đoạn trích trên nguyên trạng. Block trả YES khi đồng bộ chấp
nhận thay đổi, NO và NSError khi từ chối. Không đổi host rồi trả NO. Nếu tác vụ
asynchronous, author tự quản lý completion; YES không chứng minh tác vụ đã xong.
Không gọi lại registry đang xử lý callback hoặc gọi install/uninstall từ block.

`NMKFeatureContext` giữ host/menu weak và cung cấp:

- `attachOwnedView:error:` chỉ nhận view chưa có superview, đưa vào container riêng
  dưới menu. Không lấy/cướp view có sẵn của app. Container được tạo trước menu,
  nên feature tạo view từ callback sau này vẫn nằm đúng layer.
- `ownedContainer` để đặt frame/Auto Layout cho view của module. Container không
  nhận touch; control tương tác thuộc menu. Context từ chối khi host/container bị
  detach, thay vì persist một thay đổi lên view đã mất khỏi host.
- `addCleanup:error:` đăng ký hoàn tác theo thứ tự ngược. State có thể được cleanup
  block giữ mạnh nhưng state phải giữ context weak, tránh cycle.
- `invalidate` chạy cleanup rồi gỡ container/views do module sở hữu. Không xóa
  dữ liệu app hoặc preference tùy tiện.

Sample theme lưu style ban đầu và chỉ khôi phục nếu host vẫn mang style module
đặt cuối cùng. Nó không ghi đè một style mà app đổi sau đó. Các feature chỉ thêm
view không cần tự xóa chúng trong cleanup. Nếu feature thay state khác của host,
author phải cung cấp hoàn tác tương ứng và xác định API/điều kiện hợp lệ.

Source native là code được tin cậy của app; registry là hợp đồng dispatch, **không
phải sandbox cho code native tùy ý**. Phải có quyền tích hợp và API/implementation
phù hợp khi viết feature tác động host. JSON label không cung cấp gameplay API,
thuật toán, tài nguyên hoặc địa chỉ hợp lệ của một IPA khác.

## Bootstrap và restore

Bootstrap vẫn dùng public UIKit lifecycle cho scene và legacy, cửa sổ settlement
hữu hạn đến 6 giây, per-window session và main thread như v7. Nó đọc `menu.json`
và `features.json` từ bundle framework rồi thực hiện:

```text
context sẵn sàng / empty owned layer
  → core parse menu và lấy state đã kiểm
  → NMKCreateFeatureRegistry
  → so manifest với registrations thực tế
  → validate enabled controls
  → restore theo thứ tự tab/item trong menu, bỏ action và disabled
  → install menu
```

Restore thất bại hoặc handler/type thiếu làm session rollback owned views/style,
không để một menu “có nhãn nhưng callback không tồn tại” hiện ra như thành công.
Metadata/config lỗi không được sửa bằng poll vô hạn. Thông tin console chỉ stage,
bootstrap version 2 và code lỗi số; không log text người dùng nhập, feature value,
credential, app state hoặc device ID.

Mỗi context gắn với host/window cụ thể; state UI/private counter thuộc session.
Preference vẫn theo namespace menu; nhiều window cùng namespace chưa có đồng bộ
state live. Nếu app thay root sau cửa sổ settlement mà không có lifecycle event,
vẫn cần lần active tiếp theo hoặc integration host source phù hợp.

## Build default và custom

Default dùng source/manifest đi kèm:

```sh
python3 -B aov-ipa-menu-analysis/scripts/build_native_menu.py \
  --clang 'artifacts/toolchains/ios-linux/toolchain/linux/iphone/bin/clang' \
  --sdk 'artifacts/toolchains/ios-linux/sdk/iPhoneOS16.5.sdk' \
  --config 'aov-ipa-menu-analysis/assets/NativeMenuKit/menu.functional-example.json' \
  --output-dir 'artifacts/builds/native-functional-new-run'
```

Custom thay cặp factory/manifest, vẫn dùng loader chung:

```sh
python3 -B aov-ipa-menu-analysis/scripts/build_native_menu.py \
  --clang 'artifacts/toolchains/ios-linux/toolchain/linux/iphone/bin/clang' \
  --sdk 'artifacts/toolchains/ios-linux/sdk/iPhoneOS16.5.sdk' \
  --config 'aov-ipa-menu-analysis/assets/NativeMenuKit/menu.custom-features-example.json' \
  --features-source 'aov-ipa-menu-analysis/assets/NativeMenuKit/NMKCustomFeatures.example.m' \
  --features-manifest 'aov-ipa-menu-analysis/assets/NativeMenuKit/features.custom-example.json' \
  --output-dir 'artifacts/builds/native-custom-new-run'
```

`--features-source` và `--features-manifest` đi cùng nhau. Advanced
`--adapter-source` là đường thay toàn bootstrap riêng, không trộn với hai flag
feature registry. Output folder phải mới. Sau build, link consumer bằng demo app
để kiểm public API export, kiểm framework/IPA và ký đúng trước khi thử thiết bị.
Việc packaging không tự xác nhận chức năng UI hoặc host compatibility.

## Kiểm chứng đã thực hiện và còn thiếu

`NMKFeatureRegistry.m`, `NMKDemoFeatures.m`, `NMKCustomFeatures.example.m` và
`NMKAutoLoader.m` đã cross-compile riêng với Clang 11.1.0, iPhoneOS SDK 16.5, target
arm64 iOS 13, ARC/blocks, `-Wall -Wextra` và error cho return type/implicit function:
exit 0, không warning. Hai config validate đạt: default 5 tab/12 item enabled;
custom 2 tab/5 item, trong đó một item disabled không có adapter. Enabled ID/type
khớp manifest tương ứng. Link framework/app và archive actual là bước được ghi
riêng trong báo cáo build của lần chạy tương ứng.

Tám XCTest registry đã viết cho: duplicate registration, manifest mismatch,
range malformed không gọi handler, disabled unbound không restore/callback,
restore order và bỏ action, wrong enabled type, bool/value mismatch, cleanup
LIFO/owned view removal. **Các XCTest chưa compile hoặc chạy trên iOS trong lần
viết source này**. Main-thread/window/layout/text editor, callback accepted/reject,
restore, scene/legacy và từng feature cần thử Simulator/iPhone. Không biến native
compile thành kết luận menu hoặc 12 feature đã hoạt động trên thiết bị.
