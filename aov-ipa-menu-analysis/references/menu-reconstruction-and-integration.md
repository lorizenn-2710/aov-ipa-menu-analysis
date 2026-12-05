# Từ IPA tới cấu trúc menu và menu tự xây

## Phạm vi kết quả v6

Đợt này nhận lại bốn đường dẫn IPA và kiểm nguồn thực tế. Hai tệp nhóm A
trùng SHA-256 nên có ba mẫu độc lập. Discovery mới đọc 26 Mach-O primary,
26 A và 28 B; framework menu là AWSCognito ở primary/A, AWSS3 ở B.
Hash, CRC và audit của lần này nằm trong thư mục report được ghi tại
[menu-v6-validation.json](menu-v6-validation.json), không lấy cờ pass cũ làm
kết quả mới. Nguồn IPA được giữ nguyên, không chạy app hoặc gọi máy chủ của app.

Kết quả gồm khảo sát lõi UI/state từ code, bộ xuất cấu trúc, mã UIKit nguyên gốc
và trình chuẩn bị menu tùy chỉnh. Chưa khôi phục toàn bộ source game, chưa
tách framework gộp thành một thư viện menu độc lập, chưa compile menu mới trên
Xcode hoặc chứng minh nó chạy trong ba IPA. Các tầng đó có acceptance riêng.

## Mô hình lõi cần hiểu

```mermaid
flowchart LR
    H[Host lifecycle / scene] --> U[Menu renderer]
    U --> C[Toggle / slider / choice / action]
    C --> V[Validation + event]
    V --> A[Host feature adapter]
    A --> F[API / logic chức năng có thật]
    A -->|accepted| S[State store có namespace]
    S --> U
    P[Catalog / asset provider] --> U
    L[Link / embed / signing] --> H
```

| Tầng | Bằng chứng lấy từ IPA | Hợp đồng cho menu mới |
|---|---|---|
| Host/lifecycle | method cài UI, main queue, window/rootVC, containment | host gọi install sau khi view ở scene đúng; tháo UI khi thay host |
| Renderer/input | class/superclass, layout/gesture/event selectors, Metal calls | UIKit dùng view/control; Metal cần renderer + frame/input loop riêng |
| Schema | nhãn, page builder, control factory, metadata | ID ổn định, type/default/range/options có kiểm tra |
| State | defaults, helper ghi số/bool, migration, notification | namespace/version riêng, kiểm dữ liệu restore, đồng bộ host rõ ràng |
| Providers | cache, task queue, revision/cancel, picker | trả dữ liệu bất đồng bộ với cancellation; không tự có catalog runtime |
| Feature adapter | nơi tiêu thụ key/giá trị và code thực thi | callback nối tới API của host; mỗi feature phải được thực hiện và thử riêng |
| Packaging | load commands, platform/CPU, dependency, chữ ký | build/link/embed đúng target, ký và cài trên thiết bị phù hợp |

Các liên hệ cụ thể, địa chỉ VM, hash phương thức và giới hạn trace nằm trong
[nghiên cứu code v6](menu-core-research-v6.md). Đây là mô hình tổng hợp từ
bằng chứng, không phải class diagram được khôi phục hoàn chỉnh từ source.

## “Lấy menu” có nhiều đầu ra khác nhau

1. **Lấy cấu trúc:** exporter đọc lớp, selector/type, property/ivar/category
   giải được và hash khoảng mã. Kết quả không chứa thân source Objective-C/C++.
2. **Chép binary nguyên trạng:** giữ được bytes nhưng vẫn giữ dependency,
   import, dữ liệu global, callbacks, initialization và mọi module gộp.
   Khả năng chạy riêng chưa được chứng minh bằng hash hay một file đã chép.
3. **Dựng lại giao diện:** NativeMenuKit thực hiện bubble, panel, tabs,
   scroll, bốn kiểu control và persistence bằng mã mới. Không tự mang theo
   chức năng của game hay provider từ binary.
4. **Tích hợp vào app:** host cần load/link code, gọi lifecycle và nối adapter.
   Source phải được build và ký; một JSON hoặc framework chỉ nằm trong ZIP
   chưa chứng minh nó được load, được gắn UI hoặc thực thi feature.

Để gọi một tính năng là “đã hiểu”, theo dấu tối thiểu:
`page/control → event handler → key/type → storage/notification → consumer → effect`.
Nếu mất dấu ở consumer thì ghi rõ UI/state đã xác minh, core feature chưa rõ.
Các mục dựng từ provider, selector động, block và C++/IL2CPP có thể cần log
hoặc source bổ sung. Không suy ra thuật toán AIM/game từ nhãn hoặc khóa.

## Quy trình tái sử dụng với IPA khác

```sh
python3 scripts/validate_package.py
python3 scripts/analyze_variants.py --ipa /path/new.ipa --output /path/new-discovery.json
python3 scripts/export_menu_model.py --ipa /path/new.ipa \
  --member Payload/Example.app/Frameworks/Example.framework/Example \
  --class-prefix MyMenu --output /path/new-menu-model.json
```

Chọn member/filter từ discovery và metadata có thật. Exporter cho phép class
tùy chọn, không bắt buộc tên lớp hoặc số tab của Aov. Khi không biết tên,
đọc phần lớp được kiểm kê và mở rộng literal filter theo hướng dẫn exporter.
Danh tính, slice và giới hạn vẫn theo từng binary, không dùng offset từ mẫu cũ.

Sau đó viết schema menu mới theo [NativeMenuKit](native-menu-kit.md):

```sh
python3 scripts/prepare_native_menu.py --config assets/NativeMenuKit/menu.example.json --check-only
python3 scripts/prepare_native_menu.py --config /path/custom-menu.json \
  --target-ipa /path/new.ipa --output-dir /path/new-menu-sources
```

`--check-only` chỉ validate cấu hình. Lệnh chuẩn bị tạo source/config và
`menu-preparation.json`; file đó được publish cuối sau khi source đã chép đủ.
Đầu ra phải mới; khi lỗi I/O có thể còn thư mục dở, không có completion marker.
Assessment kiểm target nhưng không sửa nó, không giải mã, tự ký hoặc cài app.

Giới hạn schema: 1–8 tab, 1–40 item/tab, tổng tối đa 128 item; toggle, slider,
choice, action. Item ID duy nhất trong menu, namespace có phạm vi riêng;
duplicate JSON keys và dữ liệu sai type/range bị từ chối. Không giữ key bí mật
trong schema, NSUserDefaults hay báo cáo.

## Đưa menu vào app và IPA theo build workflow

Đường thực hiện ở đây là tích hợp **source host**, không phải bộ vá executable
cho mọi IPA. Có hai cách build thực tế:

| Cách | Phù hợp | Việc phải làm |
|---|---|---|
| Compile `.h/.m` cùng app target | app có source, cần tích hợp đơn giản | ARC, UIKit, resource menu.json, host gọi API và xử lý callback |
| Tạo framework target từ cùng source | nhiều app cùng dùng menu | public header/module, link, embed, resource lookup và ký nested framework |

NativeMenuKit hiện yêu cầu iOS 13+. Các IPA mẫu khai báo minimum iOS 10.0;
không coi đó là tương thích ngược. Host build mới cần deployment target phù hợp
hoặc một thiết kế fallback thực sự; chỉ đổi số trong plist không tạo fallback.
Menu kit dùng UIKit độc lập với Unity, nhưng adapter sang state/game loop
của Unity vẫn là phần phải tích hợp và thử ở host.

Host giữ instance theo scene/controller và cài trên main thread. Không dựa vào
`UIApplication.windows.firstObject`, delay cố định hoặc một singleton duy nhất
để đoán window. `currentValues` cho phép host chủ động áp state đã restore;
khởi tạo menu không tự gọi lại các action hay tuyên bố host đã đồng bộ.
Handler chạy đồng bộ, chỉ trả accepted khi host nhận thay đổi; tác vụ dài cần
cơ chế host riêng thay vì chặn main thread. Mẫu chỉ nối hai demo adapter có
thật, các ID còn lại trả lỗi để thấy rõ phần chưa được thực hiện.

Framework phải được build, link và embed đúng target/platform/kiến trúc; hướng
dẫn chính thức phân biệt link dependency với embed framework.
[Apple TN2435](https://developer.apple.com/library/archive/technotes/tn2435/_index.html).
Thay executable/resource ảnh hưởng vật liệu được ký; hash trang mã và các
special slot chỉ là một phần của xác minh chữ ký.
[Apple TN3126](https://developer.apple.com/documentation/technotes/tn3126-inside-code-signing-hashes).
Sau build/archive, dùng signing workflow của Xcode và thử cài đúng thiết bị;
không coi parser Linux là xác minh trust.

Nếu chỉ có IPA, chưa có host source/SDK/API adapter hoặc một điểm mở rộng được
hỗ trợ, kết quả hiện tại là inventory và danh sách điều kiện còn thiếu. Không
tuyên bố đã tích hợp chỉ vì copy file hoặc tạo archive. FairPlay marker,
chained fixups/PAC, code layout, signing, ABI và runtime khác nhau không được
bỏ qua để ép một cách chèn chung.

## Tiêu chí kiểm chứng

| Kết quả | Bằng chứng tối thiểu |
|---|---|
| Xuất cấu trúc thành công | source/member/slice hash, số lớp/method, phần unresolved |
| Hiểu một control | chuỗi control–handler–state–consumer có bằng chứng hoặc điểm dừng rõ |
| Chuẩn bị menu tùy ý | config mới qua validator, source/config đúng hash, không dùng tên mẫu làm điều kiện |
| Build được | Xcode build/archive thật, target SDK/platform/architecture/minimum OS ghi rõ |
| Có trong app | code linked/loaded, install được gọi trên host/scene, UI quan sát thật |
| Hoạt động đúng | thay control, adapter, effect và restore khớp; reject không đổi state |
| Tích hợp ổn | mở lạnh/nền, đổi scene/orientation, safe area, uninstall, persistence, profile/trust đã thử |

Snapshot v6 chỉ kiểm Python, metadata và source generation. V7 đã bổ sung
iPhoneOS SDK + Linux cross-toolchain, build/link module và hai app thử thật; xem
[binary integration](binary-menu-integration.md) và [demo](native-menu-demo.md).
Visual QA native, signing và device runtime vẫn chưa kiểm. Các điều khiển
generic không mặc định khôi phục feature game.

Nguồn nền tảng đã đối chiếu 2026-12-01:
[UIWindowScene](https://developer.apple.com/documentation/uikit/uiwindowscene),
[safe area](https://developer.apple.com/documentation/uikit/positioning-content-relative-to-the-safe-area),
[objc4 metadata](https://github.com/apple-oss-distributions/objc4/blob/main/runtime/objc-runtime-new.h),
[dyld pointer formats](https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/fixup-chains.h).


## Bước tiếp theo đã triển khai ở v7

V7 có `build_native_menu.py` để build framework gốc, autoloader công khai hỗ trợ
scene/legacy và `embed_native_menu.py` append dependency trong zero-padding của
main ARM64. Vì vậy IPA-only đã có một đường tích hợp giới hạn rõ, không chỉ
assessment v6. Đã đóng được primary/A/B và app thử sạch; chưa có thiết bị để
kiểm dyld/UIKit/signing. Không áp dụng cách này cho main encrypted/fat/khác CPU,
không có đủ padding hoặc metadata chưa hỗ trợ. Không dịch code/section để ép
thành công hoặc suy kết quả sang mọi IPA. Các bước source integration ở trên
vẫn phù hợp khi có source host.
