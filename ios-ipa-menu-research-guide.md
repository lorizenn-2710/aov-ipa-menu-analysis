# Cẩm nang Nghiên cứu, Thiết kế, Lập trình và Tích hợp Menu cho File IPA iOS (Từ A đến Z)

> **Phạm vi tài liệu:** Tài liệu tổng hợp toàn diện quy trình kỹ thuật để: (1) phân tích tĩnh và hiểu kiến trúc/logic của một tệp `.ipa` bất kỳ; (2) thiết kế và viết mã một framework menu nổi (overlay menu) iOS đẹp, mượt, ổn định theo chuẩn kỹ thuật phần mềm; (3) nối logic điều khiển vào state và tính năng của ứng dụng; (4) build, nhúng vào `.ipa` (hoặc source host), ký lại và kiểm chứng trên thiết bị thật.
>
> **Cơ sở đối chiếu:** Kết hợp nghiên cứu tài liệu chuẩn Apple (Mach-O, `dyld`, `UIWindowScene`, Metal, Code Signing TN2435/TN3126/TN3183), chuẩn cộng đồng kỹ thuật iOS/ImGui, và toàn bộ bằng chứng thực nghiệm v1–v8 trong kho lưu trữ `/home/phuc/Bản tải về/ipa_crack`.

---

## Mục lục

1. [Tư duy Kiến trúc: Một Menu iOS Chạy Ổn định Gồm Những Gì?](#1-tư-duy-kiến-trúc-một-menu-ios-chạy-ổn-định-gồm-những-gì)
2. [Chọn Công nghệ Vẽ Menu: UIKit vs SwiftUI vs Metal/ImGui](#2-chọn-công-nghệ-vẽ-menu-uikit-vs-swiftui-vs-metalimgui)
3. [Quy trình Nghiên cứu Một File IPA Bất kỳ để Hiểu Logic](#3-quy-trình-nghiên-cứu-một-file-ipa-bất-kỳ-để-hiểu-logic)
4. [Thiết kế Giao diện (UI/UX) Menu iOS Đẹp, Gọn, Không Phá App](#4-thiết-kế-giao-diện-uiux-menu-ios-đẹp-gọn-không-phá-app)
5. [Kiến trúc Code Sạch: Schema → State → Feature Registry → Adapter](#5-kiến-trúc-code-sạch-schema--state--feature-registry--adapter)
6. [Bộ Mã Mẫu Kỹ thuật Cốt lõi (Production Blueprints)](#6-bộ-mã-mẫu-kỹ-thuật-cốt-lõi-production-blueprints)
7. [Kỹ thuật Nối Menu với Logic Ứng dụng (Host Integration Patterns)](#7-kỹ-thuật-nối-menu-với-logic-ứng-dụng-host-integration-patterns)
8. [Build Framework, Nhúng vào IPA và Ký lại (Code Signing)](#8-build-framework-nhúng-vào-ipa-và-ký-lại-code-signing)
9. [Chẩn đoán Lỗi & Ma trận Kiểm chứng Thực tế](#9-chẩn-đoán-lỗi--ma-trận-kiểm-chứng-thực-tế)
10. [Áp dụng Trực tiếp với Bộ Công cụ Có sẵn trong Repo `ipa_crack`](#10-áp-dụng-trực-tiếp-với-bộ-công-cụ-có-sẵn-trong-repo-ipa_crack)
11. [Tài liệu Tham khảo & Nguồn Đối chiếu](#11-tài-liệu-tham-khảo--nguồn-đối-chiếu)

---

## 1. Tư duy Kiến trúc: Một Menu iOS Chạy Ổn định Gồm Những Gì?

Sai lầm phổ biến nhất khi viết menu cho iOS là dồn toàn bộ giao diện, nút bấm, lưu cấu hình và logic xử lý vào một `UIView` hoặc một file duy nhất, rồi gọi `dispatch_after(3 giây)` trong `__attribute__((constructor))` để nhét thẳng vào `windows.firstObject`. Cách làm đó thường gây ra:
- **Crash lúc khởi động** (vì UIKit/Scene chưa sẵn sàng hoặc gọi sai thread).
- **Menu biến mất hoặc lệch tọa độ** khi xoay màn hình, mở bàn phím, đổi scene hoặc app trình bày modal.
- **Kẹt cảm ứng (touch blocking)** khiến vùng trống của menu nuốt thao tác vuốt/chạm của app phía dưới.
- **UI hiển thị một đằng, logic chạy một nẻo** (bật công tắc nhưng thực tế handler lỗi hoặc chưa được cài đặt).
- **Không tái sử dụng được** sang IPA khác vì gắn cứng tên class, offset hoặc cấu trúc window của một app duy nhất.

Một kiến trúc menu chuyên nghiệp, ổn định và tái sử dụng được cho nhiều ứng dụng phải tách rõ **7 tầng độc lập**:

```mermaid
flowchart TD
    L1["1. Packaging & Mach-O Loader<br/>(.framework, LC_LOAD_DYLIB, @executable_path, CodeSign)"] --> L2
    L2["2. Lifecycle & Autoload Bootstrap<br/>(Constructor -> Main Queue -> Scene/Legacy Observer -> Session)"] --> L3
    L3["3. Presentation & Input Routing<br/>(Host Containment hoặc PassThrough UIWindow, hitTest, Safe Area)"] --> L4
    L4["4. Schema & UI Components<br/>(menu.json, Bubble, Tabs, Toggle/Slider/Choice/Text/Action)"] --> L5
    L5["5. State Store & Persistence<br/>(NSUserDefaults theo Namespace, Type Validation, Migration)"] --> L6
    L6["6. Feature Registry & Contract<br/>(features.json <-> Compiled Handlers, Rollback, Owned Layer Cleanup)"] --> L7
    L7["7. Host Feature Adapters<br/>(UIKit API, KVO/Notification, Engine Bridge, Runtime Hook)"]
```

| Tầng | Trách nhiệm duy nhất | Quy tắc vàng để không vỡ hệ thống |
|---|---|---|
| **1. Loader & Packaging** | Đưa binary `.framework` vào tiến trình hợp lệ | Giữ nguyên dependency ordinal cũ; chỉ ghi vào zero-padding header; ký bottom-up. |
| **2. Bootstrap** | Chờ UIKit/Scene thực sự sống rồi mới tạo phiên menu | Không bao giờ chạm UIKit trong constructor; hỗ trợ cả `UIWindowScene` và app Legacy không có SceneManifest. |
| **3. Presentation** | Hiển thị nổi mà không chặn thao tác của app gốc | Chỉ bubble/panel nhận touch; nền trống phải pass-through; clamp theo `safeAreaInsets`. |
| **4. Schema & UI** | Dựng giao diện từ cấu hình khai báo | Đổi nhãn/thứ tự tab qua JSON mà không phá ID; không dùng tiêu đề hiển thị làm khóa lưu trữ. |
| **5. State Store** | Lưu và khôi phục lựa chọn người dùng | Validate kiểu/miền giá trị trước khi nạp; tách UI session state (vị trí nút, tab đang mở) khỏi persisted settings. |
| **6. Feature Registry** | Kiểm tra hợp đồng giữa UI và code thực thi | Mọi mục `enabled` bắt buộc phải có handler đúng kiểu đã compile; nếu handler từ chối (`NO`), UI tự quay về giá trị cũ. |
| **7. Host Adapter** | Thực thi hành vi thật trên module hoặc app | Tách biệt hoàn toàn khỏi core UI; mọi view/thay đổi thuộc module đều đăng ký cleanup LIFO khi tháo phiên. |

---

## 2. Chọn Công nghệ Vẽ Menu: UIKit vs SwiftUI vs Metal/ImGui

Trước khi viết dòng code đầu tiên, cần chọn đúng tầng đồ họa phù hợp với loại IPA mục tiêu:

| Tiêu chí | UIKit Thuần (Objective-C) | SwiftUI (`UIHostingController`) | Metal + Dear ImGui (ObjC++) |
|---|---|---|---|
| **Độ tương thích IPA** | **Cao nhất.** Có sẵn trên mọi app iOS (kể cả app ObjC, Swift, Unity, Unreal, Cocos). Không kéo theo Swift ABI/runtime thừa. | Trung bình. Cần Swift runtime; dễ gặp lỗi pass-through vì wrapper view của `UIHostingController` tự nuốt touch. | Thấp hơn. Cần móc vào vòng lặp render (`MTKView` / `CAMetalLayer`) và tự viết ánh xạ cảm ứng iOS → `ImGuiIO`. |
| **Kích thước binary** | Rất gọn (~50–200 KB). | Trung bình – lớn. | Lớn hơn (ImGui core + font atlas + shader Metal). |
| **Bàn phím, Accessibility, Safe Area, Dynamic Type** | Tự nhiên, chuẩn Apple, hỗ trợ sẵn `UITextField`, `UISwitch`, `UISlider`, VoiceOver. | Tốt, nhưng phức tạp khi kết hợp với window nổi không làm key window. | Phải tự dựng bàn phím ảo hoặc bridge sang `UITextField` ẩn; không hỗ trợ VoiceOver chuẩn. |
| **Hiệu năng vẽ HUD 60/120 FPS** | Tốt cho menu cài đặt, bảng điều khiển, overlay tĩnh/lưới nhẹ. | Tốt cho panel tĩnh. | **Tốt nhất** cho đồ thị realtime, overlay vẽ hàng nghìn primitive mỗi khung hình trên game 3D. |
| **Cross-compile từ Linux** | **Dễ thực hiện** bằng `clang` + `ld64` + iPhoneOS SDK (đã kiểm chứng trên `ipa_crack` v7/v8). | Khó hơn nhiều ngoài Xcode. | Làm được nhưng phức tạp hơn (biên dịch shader `.metallib` hoặc compile shader runtime từ chuỗi MSL). |
| **Khuyến nghị sử dụng** | **Mặc định cho hầu hết menu IPA đa dụng** (cài đặt, debug, quản lý module, cấu hình app/game). | Chỉ dùng khi bạn kiểm soát hoàn toàn source code của app Swift hiện đại. | Chỉ dùng khi cần vẽ HUD đồ họa nặng đồng bộ từng frame với GPU Metal của app/game. |

**Kết luận thực tế:** Dùng **Objective-C + UIKit** làm khung menu chuẩn (như kiến trúc `NativeMenuKit` trong dự án) vì binary nhẹ, không đụng độ ABI Swift, dễ kiểm soát bộ nhớ ARC và gắn được lên cả app thường lẫn game Unity/Metal. Chỉ chuyển sang **Metal/ImGui** khi yêu cầu bắt buộc phải vẽ đồ họa cao tần theo từng frame GPU.

---

## 3. Quy trình Nghiên cứu Một File IPA Bất kỳ để Hiểu Logic

Không bao giờ viết adapter tính năng theo kiểu đoán mò từ tên nút. Muốn viết menu "khớp" với một file `.ipa` bất kỳ, phải đi đúng 5 bước phân tích tĩnh và ánh xạ kiến trúc:

### Bước 1: Kiểm kê cấu trúc gói & Danh tính (Identity & Packaging Audit)
Một tệp `.ipa` thực chất là tệp ZIP chứa thư mục `Payload/<TenApp>.app/`.
1. **Tính SHA-256** của tệp `.ipa` gốc để khóa phiên bản (mọi địa chỉ/offset chỉ đúng cho đúng một SHA-256 duy nhất).
2. **Đọc `Info.plist`** của app chính để lấy 6 thông số quyết định cách viết menu:
   - `CFBundleExecutable`: tên binary chính cần nạp framework.
   - `CFBundleIdentifier`: định danh app (liên quan đến signing/provisioning).
   - `MinimumOSVersion`: phiên bản iOS tối thiểu (ví dụ nhiều game khai báo `10.0` nhưng framework của bạn build cho `13.0+` → phải biết trước để xử lý).
   - `UIApplicationSceneManifest`: **cực kỳ quan trọng.** Nếu **có**, app chạy Scene Lifecycle (`UIWindowScene`). Nếu **không có** (rất phổ biến ở game Unity như 3 mẫu A/B/primary trong `ipa_crack`), app chạy Legacy AppDelegate Lifecycle — nếu menu chỉ bắt `UISceneDidActivateNotification` thì menu sẽ không bao giờ hiện!
   - `UISupportedInterfaceOrientations`: app dọc, ngang, hay xoay tự do (quyết định bố cục panel và clamp tọa độ).
3. **Liệt kê toàn bộ Mach-O bên trong** (`Payload/*.app/`, `Frameworks/`, `PlugIns/`) bằng magic bytes (`0xFEEDFACF` 64-bit, `0xCAFEBABE` Fat), **không** dựa vào tên thư mục vì framework tùy chỉnh thường mượn tên các SDK quen thuộc (như quan sát thực tế ở `ipa_crack`: `AWSCognito` ở nhóm A/primary và `AWSS3` ở nhóm B thực chất chứa mã UI menu).

### Bước 2: Soi cấu trúc Mach-O của Binary chính & Frameworks
Sử dụng `otool` (macOS), `llvm-objdump` / `readelf`-equivalents, hoặc thư viện Python (`macholib`, `LIEF`, `capstone`, hay script `analyze_variants.py` trong repo):

```sh
# 1. Kiểm tra kiến trúc (thin arm64 hay fat universal) và cờ PIE
otool -hv Payload/App.app/App

# 2. Kiểm tra danh sách thư viện động đang liên kết (LC_LOAD_DYLIB)
otool -L Payload/App.app/App

# 3. Kiểm tra LC_RPATH, LC_ENCRYPTION_INFO_64 (cryptid), LC_BUILD_VERSION
otool -l Payload/App.app/App | grep -A 6 -E "LC_RPATH|LC_ENCRYPTION_INFO_64|LC_BUILD_VERSION|LC_VERSION_MIN_IPHONEOS"

# 4. Xem bảng symbol ngoài (undefined symbols) để biết app dùng UIKit, Metal, Unity, Network...
nm -u Payload/App.app/App | head -n 50
```

**4 điều bắt buộc phải xác minh ở bước này:**
- **`cryptid` trong `LC_ENCRYPTION_INFO_64`:** Phải bằng `0` (binary đã giải mã / bản phát triển) mới phân tích tĩnh và đọc được mã máy/metadata. Nếu `cryptid == 1`, phần code trên đĩa đang mã hóa FairPlay.
- **Kiến trúc & CPU Subtype:** Xác nhận thin `arm64` (hoặc biết chính xác slice nào) để framework build ra khớp 100% kiến trúc và subtype.
- **Header Padding:** Tính khoảng trống byte `0x00` từ cuối load command cuối cùng (`sizeof(mach_header_64) + sizeofcmds`) đến `offset` của section đầu tiên (thường là `__TEXT.__text`, hay bắt đầu ở `0x4000` = 16384 byte). Khoảng trống này quyết định có thể append `LC_LOAD_DYLIB` an toàn mà không phải dịch chuyển section hay không.
- **Ranh giới Framework:** Phân biệt rõ đâu là main executable, đâu là engine (`UnityFramework`, `Flutter`, `React`), đâu là SDK hệ thống, đâu là module tùy chỉnh.

### Bước 3: Nhận diện Công nghệ Lõi & Đọc Logic theo Từng Họ App

Mỗi ngôn ngữ/engine lưu metadata và chạy logic theo cách hoàn toàn khác nhau:

#### A. Ứng dụng Objective-C / UIKit (và lớp vỏ iOS của mọi app)
- **Metadata nằm ở đâu:** Các section `__DATA_CONST.__objc_classlist`, `__objc_protolist`, `__objc_catlist`, `__objc_const`, `__TEXT.__objc_methname`.
- **Cách đọc:** Dùng `class-dump`, `dsdump`, hoặc `export_menu_model.py` để xuất danh sách class, superclass, ivar, property, method selector và type encoding.
- **Cách lần logic:** Mọi lời gọi phương thức ObjC đều đi qua `objc_msgSend(receiver, selector, ...)`. Khi disassemble (Ghidra, IDA, Hopper, Capstone), chỉ cần lần theo tham chiếu chéo (xref) tới selector name (ví dụ `setUserInterfaceStyle:`, `standardUserDefaults`, `rootViewController`, `presentViewController:animated:completion:`) là vẽ được luồng điều khiển.

#### B. Ứng dụng Swift
- **Metadata nằm ở đâu:** Swift ưu tiên static dispatch và vtable/witness table thay vì `objc_msgSend`. Metadata phản xạ nằm trong `__TEXT.__swift5_typmd`, `__swift5_fieldmd`, `__swift5_reflstr`, `__swift5_proto`.
- **Cách đọc:** Lọc symbol có tiền tố `$s` hoặc `_$s` rồi giải mã bằng `swift-demangle` (hoặc plugin Swift trong Ghidra/IDA) để thấy đúng tên module, struct/class và chữ ký hàm.
- **Lưu ý khi gắn menu:** Các `UIViewController` viết bằng Swift vẫn kế thừa từ `UIKit` (ObjC runtime), nên lớp hiển thị UIKit bên ngoài vẫn nhìn thấy và tương tác bình thường với hệ thống `UIWindow` / `UIViewController`.

#### C. Ứng dụng / Game Unity (IL2CPP) & Metal
- **Cấu trúc điển hình:**
  - Main executable nhỏ (khởi chạy app, gọi `UnityFramework`).
  - `Frameworks/UnityFramework.framework/UnityFramework`: chứa toàn bộ engine Unity + mã C# đã biên dịch thành C++ native (IL2CPP).
  - `Data/Managed/Metadata/global-metadata.dat`: chứa bảng tên class, method, field, string của tầng C# (chú ý: một số bản build có thể biến đổi/mã hóa header của `global-metadata.dat` trước khi giải mã lúc chạy trong `UnityFramework`).
  - Tầng giao diện gốc của Unity trên iOS vẫn là một `UIViewController` chứa `UnityView` (backing bởi `CAMetalLayer` / `MTKView`) do `UnityAppController` quản lý.
- **Điểm tách biệt quan trọng:**
  - Nếu menu cần chỉnh các yếu tố UI/hiển thị/công cụ chung (overlay, lưới, theme, ghi chú, bộ đếm, kiểm tra FPS/bộ nhớ, gọi API iOS): chỉ cần làm việc ở tầng **UIKit / CoreAnimation / Metal**, hoàn toàn độc lập với IL2CPP.
  - Nếu menu muốn kết nối với trạng thái bên trong app của chính bạn (hoặc app có API nội bộ rõ ràng): cần xác định chính xác cầu nối (C exported function, `NSNotification`, `NSUserDefaults` key, hoặc ObjC delegate/controller đã được kiểm chứng bằng mã máy).

### Bước 4: Lập Đồ thị Thực thi (Execution Graph) để Hiểu Thật, Không Đoán
Muốn chắc chắn mình đã hiểu logic của một thành phần trong IPA, hãy luôn điền đủ 6 mắt xích sau (theo phương pháp đã chuẩn hóa trong `ipa_crack`):

```text
Host Lifecycle  →  Renderer / UI  →  Control  →  Event Handler  →  State Store  →  Feature Consumer
```

Mỗi mắt xích phải gắn nhãn độ tin cậy rõ ràng:
- **`metadata`**: mới chỉ thấy tên class/selector/key trong bảng ký hiệu (chưa chứng minh hàm đó được gọi).
- **`code_reference`**: đã đọc disassembly/decompile thấy nhánh gọi trực tiếp (`BL`, `objc_msgSend`, `setObject:forKey:`, `postNotificationName:`).
- **`inferred`**: suy luận kiến trúc từ nhiều manh mối, cần kiểm chứng thêm.
- **`runtime_observed`**: đã quan sát trực tiếp qua log/debugger/thiết bị thật.
- **`unknown`**: dừng lại ở đây — ghi rõ điểm đứt gãy thay vì bịa tiếp logic.

> **Bài học thực tế từ `ipa_crack` v6–v7:** Thấy một nút tên `"X"` và một khóa `NSUserDefaults` tên `"key_X"` chỉ chứng minh tầng **UI → State**. Để nút đó thực sự có tác dụng, bắt buộc phải lần ra **Feature Consumer** — nơi đọc `"key_X"` (hoặc nhận `NSNotification` / callback) và biến nó thành hành động thật.

---

## 4. Thiết kế Giao diện (UI/UX) Menu iOS Đẹp, Gọn, Không Phá App

Một menu "đẹp và dùng sướng" trên điện thoại cảm ứng phải giải quyết tốt 6 bài toán cốt lõi sau:

### 4.1. Chọn chiến lược gắn UI: Host Containment vs Pass-Through `UIWindow`

Có 2 cách gắn overlay vào app iOS, mỗi cách có ưu/nhược điểm rõ rệt:

1. **Host View Containment (Gắn view overlay vào `rootViewController.view` — cách `NativeMenuKit` đang dùng):**
   - **Ưu điểm:** Không tạo `UIWindow` mới, không cướp `keyWindow`, không phá luồng `UIAlertController` hay màn hình trình bày modal của app gốc, kế thừa tự nhiên hướng xoay màn hình và `safeAreaInsets` của host controller.
   - **Nhược điểm:** Nếu app tự thay `rootViewController` đột ngột hoặc trình bày một `UIViewController` kiểu full-screen modal che lên trên `rootViewController`, menu có thể bị che cho tới khi modal đóng hoặc lần reconcile tiếp theo.
2. **Dedicated Pass-Through `UIWindow` (Cửa sổ riêng gắn vào `UIWindowScene`, `windowLevel = UIWindowLevelAlert + 1`):**
   - **Ưu điểm:** Luôn nổi trên mọi màn hình, mọi `UINavigationController` và mọi modal/sheet của app; tách biệt hoàn toàn view hierarchy khỏi app gốc.
   - **Nhược điểm:** Phải quản lý cẩn thận `keyWindow` (chỉ để `window.hidden = NO`, **không** gọi `makeKeyAndVisible` trừ khi người dùng đang gõ vào `UITextField` trên menu, xong phải nhả lại key window cho app gốc), và phải gắn đúng `UIWindowScene` trên iOS 13+.

**Lời khuyên thực dụng:**
- Với app có cấu trúc 1 màn hình chính ổn định (ví dụ game Unity/Metal toàn màn hình): **Host Containment** rất an toàn và ít tác dụng phụ nhất.
- Với app nhiều màn hình, nhiều modal/sheet/navigation push liên tục: **Pass-Through `UIWindow`** (không cướp keyWindow) giúp menu luôn truy cập được ở mọi nơi.

### 4.2. Cơ chế Pass-Through Touch (`hitTest:withEvent:`)
Bắt buộc phải override `hitTest:withEvent:` trên view nền (hoặc `UIWindow` nền) để mọi cú chạm ngoài phạm vi nút nổi (bubble) hoặc khung panel đều xuyên thẳng xuống app phía dưới:
- Nếu chạm trúng subview tương tác (bubble, panel, backdrop khi panel đang mở) → trả về subview đó.
- Nếu chạm trúng chính container/root view trong suốt → trả về `nil`.
- **Cảnh báo SwiftUI:** Nếu bọc SwiftUI trong `UIHostingController`, lớp view gốc của hosting controller thường tự chặn touch ngay cả khi nền là `Color.clear`. Phải kiểm tra `hitView == self || hitView == rootViewController.view` và kiểm tra bounds của các subview thực sự thay vì chỉ tin `Color.clear`.

### 4.3. Ngôn ngữ Thiết kế Đẹp chuẩn iOS (Modern Glassmorphism & Compact Density)
Một menu iOS trông chuyên nghiệp (giống Control Center / Dynamic Island / công cụ dev của Apple) nên tuân theo bộ quy chuẩn sau:
- **Vật liệu nền (Material):** Dùng `UIVisualEffectView` với `UIBlurEffectStyleSystemUltraThinMaterialDark` (hoặc `SystemMaterial` tự thích ứng Light/Dark) kèm viền hairline `0.5pt` màu `white alpha 0.16` và đổ bóng mềm (`shadowRadius = 16`, `shadowOpacity = 0.28`).
- **Bo góc mềm (Continuous Corners):** Bật `layer.cornerCurve = kCACornerCurveContinuous` (iOS 13+) với bán kính `18–22pt` cho panel, `12pt` cho từng card nhóm control, `full-round` cho nút nổi bubble.
- **Kích thước thích ứng (Responsive Panel):**
  - Không hardcode kích thước cố định lớn hơn màn hình nhỏ (iPhone SE / Landscape hẹp).
  - Tính kích thước từ `safeAreaLayoutGuide`: ví dụ `width = MIN(340, safeWidth - 24)`, `height = MIN(460, safeHeight - 24)`.
  - Ở chế độ **Landscape** (game nằm ngang), giảm chiều cao header và dùng bố cục tab dạng thanh bên trái hoặc thanh cuộn ngang gọn (`34pt`) để dành diện tích cho nội dung cuộn dọc.
- **Nút nổi (Floating Bubble) thông minh:**
  - Kích thước tối thiểu `44×44pt` (đạt chuẩn chạm Apple HIG).
  - Kéo thả mượt bằng `UIPanGestureRecognizer`, tự hút nhẹ về mép trái/phải gần nhất (edge snapping với spring animation `damping: 0.78`) khi thả tay, và luôn clamp trong `safeAreaInsets`.
  - Sau 3–5 giây không chạm, giảm `alpha` xuống `~0.55` để không che tầm nhìn nội dung app/game; chạm vào lập tức sáng lại `1.0`.
- **Hệ thống Control đầy đủ & rõ ràng:**
  - `toggle`: `UISwitch` kèm phụ đề trạng thái ngắn.
  - `slider`: `UISlider` + nhãn số dùng font monospaced (`monospacedDigitSystemFontOfSize:weight:`) để số không bị giật ngang khi kéo; **chỉ commit vào adapter khi thả tay** (`UIControlEventTouchUpInside | UIControlEventTouchUpOutside | UIControlEventTouchCancel`) hoặc debounce, tránh gọi adapter 120 lần/giây.
  - `choice`: Nút chọn dạng pill/segmented (2–3 mục) hoặc bảng chọn có tìm kiếm (`UISearchBar` + `UITableView`) khi có nhiều lựa chọn.
  - `text`: `UITextField` có giới hạn độ dài UTF-16, nút Done/Clear, commit khi kết thúc nhập (`textFieldDidEndEditing:`).
  - `action`: Nút nhấn có trạng thái phản hồi rõ ràng + `UIImpactFeedbackGenerator` (`prepare()` trước khi chạm).
  - **Trạng thái Disabled rõ ràng:** Mục nào chưa có adapter/bị khóa hiển thị mờ kèm lý do ngắn, không cho bấm nhầm gây hiểu lầm là bị đơ.

### 4.4. Xử lý Các Ca Khó (Edge Cases) Thường Làm Hỏng Menu
1. **Xoay màn hình & đổi kích thước (Rotation / Split View):** Lắng nghe `viewWillTransitionToSize:withTransitionCoordinator:` và `viewSafeAreaInsetsDidChange`, luôn tính lại frame panel và clamp lại vị trí bubble để không bị trôi ra ngoài màn hình.
2. **Bàn phím ảo (Keyboard Avoidance):** Khi có `UITextField` hoặc ô tìm kiếm picker, lắng nghe `UIKeyboardWillChangeFrameNotification` (hoặc dùng `view.keyboardLayoutGuide` trên iOS 15+) để đẩy panel lên theo đúng `duration` và `animationCurve` của hệ thống.
3. **Hiệu năng & Bộ nhớ:** Khi đóng panel (thu về bubble), có thể giải phóng các view nặng hoặc dừng timer cập nhật HUD. Nếu danh sách picker có ảnh/icon từ xa, bắt buộc có **request token + revision number** và hủy tác vụ cũ trong `prepareForReuse` của `UITableViewCell` (bài học từ `TDChoiceCell` / `TDImageCache` trong `ipa_crack` v6).

---

## 5. Kiến trúc Code Sạch: Schema → State → Feature Registry → Adapter

Để menu dùng được cho **nhiều file IPA khác nhau** mà không phải đập đi viết lại từ đầu, hãy áp dụng kiến trúc 4 hợp đồng chặt chẽ (đã tiến hóa và kiểm chứng đến v8 trong `NativeMenuKit`):

```mermaid
flowchart LR
    M["menu.json<br/>(UI, Tabs, Controls, Ranges)"] --> P["Strict Schema Validator<br/>(No side effects)"]
    P --> UI["Menu Controller & Views<br/>(Main Thread Only)"]
    S["NSUserDefaults<br/>(<namespace>.schemaN.values)"] <--> UI
    F["features.json<br/>(Declared IDs & Types)"] --> R["Feature Registry<br/>(Contract Gatekeeper)"]
    C["Feature Factory<br/>(Compiled Native Code)"] --> R
    UI -- "1. Apply typed value" --> R
    R -- "2. Validate type/range/enabled" --> H["Feature Handler Block"]
    H -- "YES: accept / NO+NSError: revert" --> UI
    H --> CTX["Feature Context<br/>(Owned Views + LIFO Cleanup)"]
```

### Nguyên tắc 1: Giao diện Khai báo bằng Schema (`menu.json`), Kiểm tra Chặt chẽ
Một file `menu.json` chuẩn quy định:
- `schema_version`: số nguyên xác định phiên bản cấu trúc (ví dụ `1`).
- `namespace`: định danh ngược dạng reverse-DNS (ví dụ `com.yourlab.appname.menu`), dùng để cô lập hoàn toàn dữ liệu lưu trữ khỏi app gốc và các menu khác.
- `title`: tên hiển thị trên thanh tiêu đề panel.
- `tabs`: mảng 1–8 tab, mỗi tab chứa `id`, `title`, `items`.
- Mỗi `item` gồm: `id` (ASCII duy nhất toàn menu, bất biến), `title` (nhãn hiển thị, đổi thoải mái), `type` (`toggle` | `slider` | `choice` | `text` | `action`), `enabled` (bool, mặc định `true`), và thông số theo kiểu (`default`, `min`/`max`, `options`, `max_length`).

**Quy tắc bảo vệ parser:**
- Từ chối JSON key trùng lặp (kể cả key viết bằng Unicode escape tương đương).
- Giới hạn kích thước file (ví dụ ≤ 1 MiB) và độ sâu lồng nhau (≤ 32).
- Kiểm tra `min < max`, hữu hạn (`isfinite`), và sau khi ép về `float` (vì `UISlider` dùng IEEE 754 float32) hai đầu mút vẫn phân biệt được.
- **Tuyệt đối không cho phép** chứa URL thực thi động, tên selector động hay địa chỉ bộ nhớ thô trong `menu.json`.

### Nguyên tắc 2: State Store Độc lập, Có Validate & Migration
- Toàn bộ cấu hình lưu trong 1 dictionary duy nhất tại `NSUserDefaults`: `<namespace>.schema1.values`.
- **Không bao giờ lưu `action`** (nút bấm thực thi một lần không nên tự chạy lại lúc mở app!).
- **Tách UI Session State khỏi Persisted State:** Tab đang chọn, vị trí cuộn, vị trí nút bubble đang kéo giữ trong bộ nhớ phiên; chỉ giá trị cấu hình tính năng mới ghi xuống `NSUserDefaults`.
- **Tự chữa lỗi dữ liệu cũ:** Khi khởi động, nếu giá trị đọc từ `NSUserDefaults` sai kiểu (ví dụ trước là `toggle`, nay đổi thành `slider`) hoặc vượt quá `[min, max]` / vượt số lượng `options`, tự động quay về `default` thay vì crash.
- **Không lưu dữ liệu nhạy cảm** (token, mật khẩu, credential) trong `NSUserDefaults`.

### Nguyên tắc 3: Feature Registry — Chấm dứt Tình trạng "Nút Giả / Không Tác Dụng"
Đây là điểm nâng cấp quan trọng nhất của kiến trúc hiện đại (bản v8):
- Bên cạnh `menu.json`, có thêm `features.json` khai báo đúng danh sách `{id, type}` mà code native thực sự cung cấp.
- Khi module nạp, hàm factory C cố định (ví dụ `NMKCreateFeatureRegistry(context, &error)`) đăng ký các block handler thật bằng code Objective-C/C/C++.
- **Đối chiếu 2 chiều lúc khởi động:**
  1. `features.json` phải khớp 100% với các handler thực sự được đăng ký trong binary (chống trường hợp sửa JSON nhưng quên compile handler).
  2. Mọi mục `enabled: true` trong `menu.json` phải có handler tương ứng đúng `id` và đúng `type`.
  3. Mục `enabled: false` không cần handler, không được restore và bị từ chối nếu gọi lập trình.
- **Khôi phục an toàn (Transactional Restore):** Khi khởi động, duyệt các mục `enabled` theo đúng thứ tự trong `menu.json` (bỏ qua `action`), gọi handler với giá trị đã validate. Nếu bất kỳ mục nào thất bại, gọi `[context invalidate]` để hoàn tác sạch sẽ (rollback) toàn bộ view/trạng thái đã tạo, không để lại giao diện hỏng nửa vời.

### Nguyên tắc 4: Quản lý Vòng đời & Dọn dẹp (`FeatureContext` + LIFO Cleanup)
- `FeatureContext` giữ `weak` reference tới `host` và `menu` (tuyệt đối không tạo retain cycle).
- Mọi view trang trí/overlay do tính năng tạo ra (như lưới căn chỉnh, nhãn FPS, thanh trạng thái) được gắn vào một `ownedContainer` phi tương tác (`userInteractionEnabled = NO`) nằm ngay dưới lớp menu.
- Mỗi khi một tính năng thay đổi trạng thái của host (ví dụ đổi `overrideUserInterfaceStyle`), nó đăng ký một block dọn dẹp qua `[context addCleanup:^{ ... }]`.
- Khi menu bị gỡ (`uninstall`) hoặc window đóng, `[context invalidate]` chạy toàn bộ cleanup block theo thứ tự **ngược (LIFO)** rồi xóa `ownedContainer`. Đặc biệt, khi khôi phục thuộc tính host (như theme), chỉ khôi phục nếu giá trị hiện tại vẫn bằng giá trị mà module đã đặt — không ghi đè thay đổi mới của chính app.

---

## 6. Bộ Mã Mẫu Kỹ thuật Cốt lõi (Production Blueprints)

Các đoạn mã dưới đây viết bằng **Objective-C (ARC, iOS 13+)** theo đúng chuẩn biên dịch chặt (`-Wall -Wextra -Werror=implicit-function-declaration`), tách thành từng mô-đun rõ ràng để dễ ghép thành framework thực tế.

### 6.1. Blueprint 1: Cửa sổ & Container Xuyên Thấu Cảm Ứng (`PassThrough`)

Dùng cho lớp overlay gắn lên host view hoặc cửa sổ độc lập:

```objc
// PassThroughOverlay.h/.m
#import <UIKit/UIKit.h>

@interface MYPassThroughView : UIView
@end

@implementation MYPassThroughView
- (UIView *)hitTest:(CGPoint)point withEvent:(UIEvent *)event {
    UIView *hit = [super hitTest:point withEvent:event];
    // Chạm vào nền trống -> trả nil để sự kiện xuyên xuống app gốc
    return (hit == self) ? nil : hit;
}
@end

@interface MYPassThroughWindow : UIWindow
@end

@implementation MYPassThroughWindow
- (UIView *)hitTest:(CGPoint)point withEvent:(UIEvent *)event {
    UIView *hit = [super hitTest:point withEvent:event];
    if (hit == self || hit == self.rootViewController.view) {
        return nil;
    }
    return hit;
}
@end
```

### 6.2. Blueprint 2: Khởi động Tự động An toàn (Safe Autoloader — Hỗ trợ cả Scene & Legacy)

**Nguyên tắc sống còn:** Constructor (`__attribute__((constructor))`) chạy trước `main()`, lúc UIKit chưa tồn tại. Do đó constructor **chỉ** đưa việc đăng ký observer sang `dispatch_get_main_queue()`, sử dụng **generation token** để gom sự kiện, cửa sổ thử lại hữu hạn (0 → 6 giây, không poll vô hạn), và dùng `NSMapTable` (weak key → strong session) để hỗ trợ nhiều window mà không rò rỉ bộ nhớ.

```objc
// MYMenuAutoLoader.m
#import <UIKit/UIKit.h>

@interface MYMenuSession : NSObject
@property (nonatomic, weak) UIWindow *window;
@property (nonatomic, weak) UIViewController *hostController;
@property (nonatomic, strong) id menuController;
- (void)teardown;
@end

@implementation MYMenuSession
- (void)teardown {
    // Gọi uninstall menu & invalidate FeatureContext tại đây
    self.menuController = nil;
}
@end

@interface MYMenuBootstrapManager : NSObject
@property (nonatomic, strong) NSMapTable<UIWindow *, MYMenuSession *> *sessions;
@property (nonatomic, assign) NSUInteger reconcileGeneration;
+ (instancetype)sharedManager;
- (void)startObserving;
@end

@implementation MYMenuBootstrapManager

+ (instancetype)sharedManager {
    static MYMenuBootstrapManager *instance = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        instance = [[self alloc] init];
    });
    return instance;
}

- (instancetype)init {
    self = [super init];
    if (self) {
        _sessions = [NSMapTable weakToStrongObjectsMapTable];
    }
    return self;
}

- (void)startObserving {
    NSNotificationCenter *nc = [NSNotificationCenter defaultCenter];
    NSArray<NSNotificationName> *events = @[
        UIApplicationDidBecomeActiveNotification,
        UIWindowDidBecomeVisibleNotification,
        UIWindowDidBecomeHiddenNotification,
        UISceneDidActivateNotification,
        UISceneDidDisconnectNotification
    ];
    for (NSNotificationName name in events) {
        [nc addObserver:self selector:@selector(scheduleReconcileWindow) name:name object:nil];
    }
    [self scheduleReconcileWindow];
}

// Gom nhiều event liên tiếp bằng generation token; chỉ retry hữu hạn tối đa 6s
- (void)scheduleReconcileWindow {
    NSAssert([NSThread isMainThread], @"Must run on main thread");
    self.reconcileGeneration += 1;
    NSUInteger gen = self.reconcileGeneration;

    NSArray<NSNumber *> *delays = @[@0.0, @0.25, @0.75, @1.5, @3.0, @6.0];
    for (NSNumber *delay in delays) {
        int64_t ns = (int64_t)(delay.doubleValue * (double)NSEC_PER_SEC);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, ns), dispatch_get_main_queue(), ^{
            if (self.reconcileGeneration != gen) return; // Bỏ qua đợt cũ
            [self reconcileActiveWindows];
        });
    }
}

// Tìm toàn bộ window hợp lệ cho cả app Scene (iOS 13+) và app Legacy (Game/Unity cũ)
- (NSArray<UIWindow *> *)eligibleHostWindows {
    UIApplication *app = [UIApplication sharedApplication];
    if (!app) return @[];

    NSMutableArray<UIWindow *> *result = [NSMutableArray array];
    NSSet<UIScene *> *scenes = app.connectedScenes;

    if (scenes.count > 0) {
        // Nhánh 1: Scene-based Lifecycle
        for (UIScene *scene in scenes) {
            if (![scene isKindOfClass:[UIWindowScene class]]) continue;
            UIWindowScene *ws = (UIWindowScene *)scene;
            if (ws.activationState != UISceneActivationStateForegroundActive) continue;
            for (UIWindow *w in ws.windows) {
                if ([self isValidHostWindow:w]) [result addObject:w];
            }
        }
    } else if (app.applicationState == UIApplicationStateActive) {
        // Nhánh 2: Legacy Lifecycle (không có UIApplicationSceneManifest)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        for (UIWindow *w in app.windows) {
            if ([self isValidHostWindow:w]) [result addObject:w];
        }
#pragma clang diagnostic pop
    }
    return result;
}

- (BOOL)isValidHostWindow:(UIWindow *)window {
    if (!window || window.hidden || window.alpha <= 0.01) return NO;
    if (window.windowLevel != UIWindowLevelNormal) return NO;
    UIViewController *root = window.rootViewController;
    if (!root || !root.isViewLoaded || !root.view.window) return NO;
    return YES;
}

- (void)reconcileActiveWindows {
    NSArray<UIWindow *> *activeWindows = [self eligibleHostWindows];
    NSSet<UIWindow *> *activeSet = [NSSet setWithArray:activeWindows];

    // 1. Dọn session của các window đã ẩn hoặc đã thay rootViewController
    NSArray<UIWindow *> *tracked = [[self.sessions keyEnumerator] allObjects];
    for (UIWindow *w in tracked) {
        MYMenuSession *session = [self.sessions objectForKey:w];
        if (![activeSet containsObject:w] || session.hostController != w.rootViewController) {
            [session teardown];
            [self.sessions removeObjectForKey:w];
        }
    }

    // 2. Gắn session mới cho window hợp lệ chưa có menu
    for (UIWindow *w in activeWindows) {
        if ([self.sessions objectForKey:w]) continue;
        MYMenuSession *session = [[MYMenuSession alloc] init];
        session.window = w;
        session.hostController = w.rootViewController;
        // Đọc menu.json + features.json từ [NSBundle bundleForClass:[self class]]
        // Tạo FeatureContext -> Registry -> Validate -> Restore -> Install UI
        [self.sessions setObject:session forKey:w];
    }
}

@end

// Entry point của framework khi dyld nạp vào tiến trình
__attribute__((constructor))
static void MYMenuFrameworkDidLoad(void) {
    dispatch_async(dispatch_get_main_queue(), ^{
        [[MYMenuBootstrapManager sharedManager] startObserving];
    });
}
```

### 6.3. Blueprint 3: Thiết kế Nút Nổi (Bubble) Kéo Thả Mượt + Hút Mép + Safe Area

```objc
// Xử lý kéo thả nút nổi và tự căn về mép gần nhất trong Safe Area
- (void)handleBubblePan:(UIPanGestureRecognizer *)pan {
    UIView *container = self.overlayContainer;
    UIView *bubble = self.bubbleButton;
    if (!container || !bubble) return;

    if (pan.state == UIGestureRecognizerStateBegan) {
        [self.hapticGenerator prepare];
        self.bubbleStartCenter = bubble.center;
        bubble.alpha = 1.0;
    } else if (pan.state == UIGestureRecognizerStateChanged) {
        CGPoint delta = [pan translationInView:container];
        CGPoint next = CGPointMake(self.bubbleStartCenter.x + delta.x,
                                   self.bubbleStartCenter.y + delta.y);
        bubble.center = [self clampedBubbleCenter:next inContainer:container];
    } else if (pan.state == UIGestureRecognizerStateEnded ||
               pan.state == UIGestureRecognizerStateCancelled) {
        UIEdgeInsets insets = container.safeAreaInsets;
        CGFloat halfW = bubble.bounds.size.width * 0.5;
        CGFloat margin = 10.0;
        CGFloat leftX = insets.left + margin + halfW;
        CGFloat rightX = container.bounds.size.width - insets.right - margin - halfW;

        CGPoint current = [self clampedBubbleCenter:bubble.center inContainer:container];
        CGFloat targetX = (current.x < container.bounds.size.width * 0.5) ? leftX : rightX;
        CGPoint snapped = [self clampedBubbleCenter:CGPointMake(targetX, current.y) inContainer:container];

        [self.hapticGenerator impactOccurred];
        [UIView animateWithDuration:0.32
                              delay:0
             usingSpringWithDamping:0.78
              initialSpringVelocity:0.4
                            options:UIViewAnimationOptionAllowUserInteraction
                         animations:^{
            bubble.center = snapped;
        } completion:nil];
    }
}

- (CGPoint)clampedBubbleCenter:(CGPoint)point inContainer:(UIView *)container {
    UIEdgeInsets insets = container.safeAreaInsets;
    CGFloat halfW = self.bubbleButton.bounds.size.width * 0.5;
    CGFloat halfH = self.bubbleButton.bounds.size.height * 0.5;
    CGFloat margin = 10.0;

    CGFloat minX = insets.left + margin + halfW;
    CGFloat maxX = MAX(minX, container.bounds.size.width - insets.right - margin - halfW);
    CGFloat minY = insets.top + margin + halfH;
    CGFloat maxY = MAX(minY, container.bounds.size.height - insets.bottom - margin - halfH);

    return CGPointMake(MIN(MAX(point.x, minX), maxX),
                       MIN(MAX(point.y, minY), maxY));
}
```

### 6.4. Blueprint 4: Kiến trúc Metal + Dear ImGui (Khi Cần Vẽ HUD 60/120 FPS)

Nếu ứng dụng mục tiêu cần vẽ đồ họa realtime đồng bộ GPU thay vì UIKit:
1. **Multipass trên `MTKView` hiện có:** Sau khi render pass của app kết thúc, đặt `passDescriptor.colorAttachments[0].loadAction = MTLLoadActionLoad;` (để không xóa khung hình của app), khởi tạo `ImGui_ImplMetal_NewFrame(passDescriptor)` → `ImGui::NewFrame()` → dựng cửa sổ ImGui → `ImGui::Render()` → `ImGui_ImplMetal_RenderDrawData(...)`.
2. **Bảo vệ `drawable == nil`:** Khi app vào nền hoặc bị che khuất, `view.currentDrawable` trả về `nil`. Bắt buộc kiểm tra `if (!drawable || !passDescriptor) return;` ngay đầu `drawInMTKView:` để tránh crash Metal validation.
3. **Ánh xạ cảm ứng Retina:** Nhân tọa độ `UITouch` với `view.contentScaleFactor` (2.0 hoặc 3.0) trước khi nạp vào `io.AddMousePosEvent(...)`, đồng bộ `io.DisplaySize` với `view.drawableSize`. Khi `ImGui::GetIO().WantCaptureMouse == true`, chặn truyền sự kiện xuống app/game bên dưới; ngược lại cho xuyên qua.

---

## 7. Kỹ thuật Nối Menu với Logic Ứng dụng (Host Integration Patterns)

Một menu đẹp nhưng không nối vào logic thật thì chỉ là vỏ rỗng. Tùy theo bạn có **source code của app** hay chỉ có **IPA binary của mình**, hãy chọn tầng nối theo thứ tự ưu tiên từ an toàn nhất xuống sâu nhất:

| Mức ưu tiên | Kỹ thuật nối | Phù hợp khi | Mức độ ổn định |
|---|---|---|---|
| **1 (Tốt nhất)** | **Protocol / Callback / Feature Factory trực tiếp** | Có source app hoặc xây module/plugin chính thức | Rất cao — kiểm lỗi ngay lúc compile. |
| **2** | **Public UIKit / System APIs** (`overrideUserInterfaceStyle`, `ownedContainer` overlay, `UIScreen`, `NSNotificationCenter`, `AVAudioSession`, `CADisplayLink` FPS monitor) | Tích hợp vào IPA bất kỳ mà không phụ thuộc nội bộ app | Rất cao — sống sót qua các bản cập nhật app. |
| **3** | **App State / Notification Bridge** (gửi/nhận `NSNotification` hoặc key cấu hình đã xác minh ở Bước 3) | App có sẵn kiến trúc event-driven hoặc preference được consumer đọc realtime | Cao nếu đã chứng minh bằng chứng `code_reference`. |
| **4 (Cẩn trọng)** | **Safe Objective-C Method Swizzling** | Cần quan sát hoặc mở rộng hành vi một method UIKit/ObjC cụ thể mà không có delegate/notification | Trung bình — dễ xung đột nếu 2 thư viện cùng swizzle 1 selector. |

### Mẫu Method Swizzling An toàn (Chuẩn Công nghiệp — Không Phá Superclass)

Nếu trường hợp bắt buộc phải dùng ObjC runtime swizzling trên một class mục tiêu (ví dụ ghi nhận sự kiện lifecycle hoặc thay đổi màn hình mà app không phát notification), **luôn** dùng mẫu `dispatch_once` + `class_addMethod` + `class_replaceMethod` dưới đây thay vì gọi thẳng `method_exchangeImplementations`:

```objc
#import <objc/runtime.h>

static void MYSwizzleInstanceMethod(Class cls, SEL originalSel, SEL swizzledSel) {
    Method originalMethod = class_getInstanceMethod(cls, originalSel);
    Method swizzledMethod = class_getInstanceMethod(cls, swizzledSel);
    if (!originalMethod || !swizzledMethod) return;

    // Thử thêm method mới trực tiếp vào subclass để không vô tình sửa superclass
    BOOL didAdd = class_addMethod(cls,
                                  originalSel,
                                  method_getImplementation(swizzledMethod),
                                  method_getTypeEncoding(swizzledMethod));
    if (didAdd) {
        class_replaceMethod(cls,
                            swizzledSel,
                            method_getImplementation(originalMethod),
                            method_getTypeEncoding(originalMethod));
    } else {
        method_exchangeImplementations(originalMethod, swizzledMethod);
    }
}
```

**3 quy tắc kỷ luật khi viết Adapter tính năng:**
1. **Mọi thay đổi đều phải có hoàn tác (Cleanup):** Nếu adapter thêm subview, observer, hoặc đổi thuộc tính của host, đăng ký ngay block dọn dẹp vào `FeatureContext`.
2. **Không bao giờ đổi host rồi trả `NO`:** Kiểm tra toàn bộ điều kiện hợp lệ (kiểu dữ liệu, phạm vi, trạng thái host) **trước** khi tạo side effect.
3. **Không chặn Main Thread:** Nếu tính năng cần đọc đĩa, tính toán lớn hoặc gọi mạng, handler đồng bộ chỉ nhận lệnh + kích hoạt tác vụ trên background queue, và cập nhật kết quả UI quay lại `dispatch_get_main_queue()`.

---

## 8. Build Framework, Nhúng vào IPA và Ký lại (Code Signing)

### 8.1. Con đường A — Tích hợp ở Source Host (Xcode)
1. Thêm core UI (`NMKMenuController.h/.m`) và `NMKFeatureRegistry.h/.m` + file feature của app vào target (ARC, iOS 13+). **Không** đưa file `NMKAutoLoader.m` vào nếu app chủ động gọi `installInHostViewController:error:`; không đưa file `*Tests.m` hoặc `NMKDemoApp.m` vào app target.
2. Thêm `menu.json` và `features.json` vào **Copy Bundle Resources**.
3. Nếu dùng `NSUserDefaults`, hợp nhất khai báo `NSPrivacyAccessedAPICategoryUserDefaults` với mã lý do `CA92.1` vào `PrivacyInfo.xcprivacy` (theo Apple TN3183).
4. Nếu tách thành Dynamic Framework target riêng: thiết lập **Embed & Sign** (Apple TN2435) để Xcode copy vào `App.app/Frameworks/`, thiết lập `LC_RPATH = @executable_path/Frameworks` và ký framework trước app.

### 8.2. Con đường B — Build Framework & Nhúng vào File `.ipa` Đã Giải mã (Binary Integration)

Khi chỉ có tệp `.ipa` (thin ARM64, `cryptid == 0`, có quyền tích hợp hợp lệ), quy trình chuẩn gồm 4 công đoạn:

#### Công đoạn 1: Compile & Link Dynamic Framework (`.framework`)
Cấu trúc bắt buộc của `MyMenu.framework/`:
```text
MyMenu.framework/
├── MyMenu                   # Mach-O MH_DYLIB thin arm64, platform iPhoneOS
├── Info.plist               # CFBundlePackageType=FMWK, CFBundleExecutable=MyMenu, MinimumOSVersion=13.0
├── menu.json                # Schema đã qua validator
├── features.json            # Manifest khớp đúng các handler đã compile
└── PrivacyInfo.xcprivacy    # Khai báo Required Reason API (UserDefaults CA92.1)
```

**Các cờ biên dịch & link sống còn:**
- Target: `-target arm64-apple-ios13.0` (khớp CPU subtype của app gốc).
- Install Name: `-install_name @rpath/MyMenu.framework/MyMenu`.
- **Cảnh báo Public Visibility (lỗi thực tế đã phát hiện ở `ipa_crack` v7):** Không bật cờ ẩn toàn bộ symbol (`-fvisibility=hidden`) cho public class nếu bạn muốn demo app hoặc host có thể link vào class của framework; phải đánh dấu export rõ (`__attribute__((visibility("default")))` / `FOUNDATION_EXPORT`).
- Chỉ compile **duy nhất một** hàm `NMKCreateFeatureRegistry` trong mỗi framework để tránh trùng symbol linker.

#### Công đoạn 2: Chèn `LC_LOAD_DYLIB` An toàn vào Main Executable
Để `dyld` tự nạp framework khi app mở, thêm 1 lệnh `LC_LOAD_DYLIB` vào Mach-O header của binary chính (`Payload/<App>.app/<Executable>`):
- Đường dẫn nạp trực tiếp: `@executable_path/Frameworks/MyMenu.framework/MyMenu` (cách này hoạt động tin cậy kể cả khi binary gốc không có sẵn `LC_RPATH = @executable_path/Frameworks`).
- **Quy tắc bất biến để không làm hỏng binary:**
  1. **Append vào cuối danh sách load command hiện có** (không chèn vào giữa) để giữ nguyên hoàn toàn thứ tự/ordinal của toàn bộ dependency cũ (tránh làm lệch bảng binding/chained fixups).
  2. **Chỉ ghi vào vùng zero-padding có sẵn** giữa cuối load commands và offset của section đầu tiên. Nếu không đủ byte `0x00`, **dừng lại báo lỗi** — không tự ý dịch section/segment vì sẽ phá vỡ địa chỉ VM và offset mã máy.
  3. Cập nhật đúng 2 trường trong `mach_header_64`: `ncmds += 1` và `sizeofcmds += cmdsize` (bội số 8 byte trên ARM64).
  4. Kiểm tra `MinimumOSVersion` trong `Info.plist` của app: nếu thấp hơn minimum OS của framework mới (ví dụ `10.0` < `13.0`), chỉ nâng lên bằng mức của framework, không bao giờ hạ xuống.

#### Công đoạn 3: Đóng gói lại `.ipa` & Kiểm toán Toàn vẹn
- Giữ nguyên byte/SHA-256 của toàn bộ member gốc (trừ main executable và `Info.plist` nếu phải nâng minimum OS).
- Chép các tệp regular của `MyMenu.framework` vào `Payload/<App>.app/Frameworks/MyMenu.framework/` (không chứa symlink, không trùng tên case-insensitive).
- Kiểm tra lại bằng công cụ audit: mọi dependency được giải quyết đúng đường dẫn, không hỏng cấu trúc ZIP/CRC, xác nhận lỗi chữ ký cũ là đúng dự kiến (`code_page_hash_mismatch` ở main binary và `embedded_code_signature_absent` ở framework mới).

#### Công đoạn 4: Ký lại (Resign) Chuẩn Apple TN3126 (Bắt buộc trước khi cài iPhone)
Mọi thay đổi vào executable, `Info.plist`, framework hoặc `PrivacyInfo.xcprivacy` đều làm mất hiệu lực chữ ký số cũ. Khi ký lại bằng Xcode / `codesign` (macOS) hoặc công cụ ký có certificate/provisioning profile hợp lệ, **bắt buộc tuân thủ thứ tự từ trong ra ngoài (Bottom-Up)**:

1. Xóa `_CodeSignature` cũ trong `.app`, `Frameworks/*`, `PlugIns/*`.
2. Thay `embedded.mobileprovision` khớp `CFBundleIdentifier` và các capability trong `entitlements.plist`.
3. **Ký `PlugIns/*.appex`** trước (nếu có, kèm entitlements riêng của extension).
4. **Ký toàn bộ `Frameworks/*.framework` và `*.dylib`** (bao gồm cả framework menu mới thêm vào).
5. **Ký gói `Payload/<App>.app` cuối cùng** với `entitlements.plist` chính.

```sh
# Minh họa thứ tự ký Bottom-Up trên macOS bằng codesign
for frm in Payload/App.app/Frameworks/*.framework; do
  codesign --force --sign "Apple Development: Your Name (TEAMID)" --timestamp=none "$frm"
done
codesign --force --sign "Apple Development: Your Name (TEAMID)" \
  --entitlements entitlements.plist --timestamp=none Payload/App.app
```

---

## 9. Chẩn đoán Lỗi & Ma trận Kiểm chứng Thực tế

Khi menu không hiện hoặc app bị văng sau khi tích hợp, luôn khoanh vùng theo đúng 5 tầng từ thấp lên cao (không đoán mò):

| Tầng lỗi | Triệu chứng thường gặp | Nguyên nhân gốc điển hình | Cách kiểm tra & khắc phục |
|---|---|---|---|
| **1. Đóng gói / ZIP** | Công cụ cài báo gói lỗi ngay lập tức | Đường dẫn không bắt đầu từ `Payload/*.app/`, `Info.plist` hỏng, symlink hoặc trùng tên khác hoa/thường. | Kiểm `zip -T`, kiểm tra cấu trúc `Payload/` và parse lại `Info.plist`. |
| **2. Chữ ký / Profile** | Cài thất bại hoặc vừa bấm mở app văng ngay (mã chết AMFI / `SIGKILL Code Signing`) | Quên ký framework mới; ký sai thứ tự (ký app trước framework); `entitlements` lệch `mobileprovision`; sửa `PrivacyInfo.xcprivacy` mà chưa ký lại. | Xác minh ký Bottom-Up; dùng `codesign --verify --deep --strict -vvv Payload/App.app` (macOS) hoặc `audit_installation.py`. |
| **3. Loader (`dyld`)** | Crash ngay trước `main()`, crash log ghi `dyld: Library not loaded` | Đường dẫn `LC_LOAD_DYLIB` sai tên; thiếu file trong `Frameworks/`; sai kiến trúc/CPU subtype; `MinimumOSVersion` cao hơn iOS máy test. | Kiểm `otool -L` của main binary so với đường dẫn thật trong `Frameworks/`; kiểm CPU subtype và iOS version. |
| **4. Lifecycle / UI** | App chạy bình thường nhưng không thấy nút menu, hoặc bị kẹt cảm ứng | App không có SceneManifest (Legacy) mà loader chỉ bắt Scene; gọi UIKit trong constructor; quên override `hitTest:withEvent:`; không giữ strong reference cho session/window. | Bật log bootstrap có prefix (chỉ ghi stage & mã lỗi số); thử nghiệm trước trên 2 app Demo sạch (1 Legacy + 1 Scene). |
| **5. Feature / Adapter** | Menu hiện nhưng bấm nút không đổi gì, bị revert hoặc crash khi bấm | Thiếu handler khớp ID/type; gọi UIKit trên background thread; retain cycle trong cleanup block; slider spam adapter liên tục. | Kiểm tra đối chiếu `menu.json` ↔ `features.json` ↔ factory; chạy unit test/XCTest cho từng handler; assert `isMainThread`. |

### Chiến lược Kiểm thử 2 Bước (Clean Demo First — Target IPA Second)
Luôn tách bạch lỗi của **menu** với lỗi của **app mục tiêu**:
1. **Bước 1 — App Demo sạch (Legacy + Scene):** Link framework vào 2 app thử tối giản (1 app dùng SceneDelegate, 1 app dùng AppDelegate thuần). Nếu menu hiện đẹp, kéo thả mượt, xoay ngang/dọc ổn, bật/tắt/lưu/khôi phục state và mọi feature chạy đúng trên cả 2 app Demo → chứng minh lõi framework và autoloader đã ổn định.
2. **Bước 2 — Nhúng vào IPA mục tiêu:** Ký lại và kiểm thử toàn bộ checklist: mở lạnh (cold launch) → đóng hẳn mở lại (persistence restore) → chuyển nền/quay lại (background/foreground) → xoay màn hình → chạm xuyên qua nền menu xuống app gốc → mở/đóng bàn phím → kiểm từng control.

---

## 10. Áp dụng Trực tiếp với Bộ Công cụ Có sẵn trong Repo `ipa_crack`

Kho lưu trữ `/home/phuc/Bản tải về/ipa_crack` đã có sẵn toàn bộ chuỗi công cụ Python + Objective-C + cross-toolchain iOS chạy trực tiếp trên Linux để thực hành quy trình trên:

```sh
cd "/home/phuc/Bản tải về/ipa_crack"

# 1. Phân tích một file IPA mới bất kỳ (quét mọi Mach-O, phân loại thành phần)
python3 -B aov-ipa-menu-analysis/scripts/analyze_variants.py \
  --ipa "/duong/dan/toi/app.ipa" \
  --output "artifacts/reports/new-app-discovery.json"

# 2. Xuất cấu trúc lớp/selector/ivar của một binary mục tiêu trong IPA
python3 -B aov-ipa-menu-analysis/scripts/export_menu_model.py \
  --ipa "/duong/dan/toi/app.ipa" \
  --member "Payload/Example.app/Frameworks/Target.framework/Target" \
  --class-prefix "Prefix" \
  --output "artifacts/reports/new-app-model.json"

# 3. Kiểm tra hợp lệ file cấu hình menu.json của bạn
python3 -B aov-ipa-menu-analysis/scripts/prepare_native_menu.py \
  --config "aov-ipa-menu-analysis/assets/NativeMenuKit/menu.functional-example.json" \
  --check-only

# 4. Build NativeMenuKit.framework ARM64 iOS 13+ ngay trên Linux (bản v8 với Feature Registry)
python3 -B aov-ipa-menu-analysis/scripts/build_native_menu.py \
  --clang "artifacts/toolchains/ios-linux/toolchain/linux/iphone/bin/clang" \
  --sdk "artifacts/toolchains/ios-linux/sdk/iPhoneOS16.5.sdk" \
  --config "aov-ipa-menu-analysis/assets/NativeMenuKit/menu.custom-features-example.json" \
  --features-source "aov-ipa-menu-analysis/assets/NativeMenuKit/NMKCustomFeatures.example.m" \
  --features-manifest "aov-ipa-menu-analysis/assets/NativeMenuKit/features.custom-example.json" \
  --output-dir "artifacts/builds/my-custom-framework"

# 5. Build 2 app Demo sạch (Legacy & Scene) để kiểm chứng framework trước
python3 -B aov-ipa-menu-analysis/scripts/build_menu_demo.py \
  --clang "artifacts/toolchains/ios-linux/toolchain/linux/iphone/bin/clang" \
  --sdk "artifacts/toolchains/ios-linux/sdk/iPhoneOS16.5.sdk" \
  --framework-dir "artifacts/builds/my-custom-framework/NativeMenuKit.framework" \
  --output-dir "artifacts/builds/my-custom-demo"

# 6. Nhúng framework vào một file IPA hợp lệ (cần đúng SHA-256 nguồn)
python3 -B aov-ipa-menu-analysis/scripts/embed_native_menu.py \
  --ipa "/duong/dan/toi/app.ipa" \
  --expected-source-sha256 "SHA256_64_KY_TU_CUA_IPA" \
  --framework-dir "artifacts/builds/my-custom-framework/NativeMenuKit.framework" \
  --output-dir "artifacts/builds/my-embedded-ipa"

# 7. Audit tĩnh gói IPA sau khi nhúng (kiểm Mach-O, dependency, chữ ký cần ký lại)
python3 -B aov-ipa-menu-analysis/scripts/audit_installation.py \
  --ipa "artifacts/builds/my-embedded-ipa/NativeMenuKit-embedded-resign-required.ipa" \
  --output "artifacts/reports/my-embedded-audit.json"
```

**Để thêm tính năng mới của riêng bạn (không sửa lõi `NMKAutoLoader.m`):**
1. Định nghĩa control mới trong `my-menu.json`.
2. Khai báo cặp `{id, type}` trong `my-features.json`.
3. Viết 1 file `MyFeatures.m` triển khai duy nhất hàm `NMKCreateFeatureRegistry(NMKFeatureContext *context, NSError **error)`, đăng ký từng handler + cleanup block (tham khảo `aov-ipa-menu-analysis/assets/NativeMenuKit/NMKCustomFeatures.example.m`).
4. Chạy lại bước 4 → 5 → 6 → ký lại Bottom-Up → thử trên thiết bị.

---

## 11. Tài liệu Tham khảo & Nguồn Đối chiếu

Tài liệu kỹ thuật đã tra cứu và đối chiếu tính đến ngày `2026-12-01`:

1. **Apple Developer Documentation — `UIWindowScene` & Lifecycle:**
   https://developer.apple.com/documentation/uikit/uiwindowscene
2. **Apple Developer Documentation — Positioning Content Relative to the Safe Area:**
   https://developer.apple.com/documentation/uikit/positioning-content-relative-to-the-safe-area
3. **Apple Developer Documentation — `UserDefaults`:**
   https://developer.apple.com/documentation/foundation/userdefaults
4. **Apple Technical Note TN2435 — Embedding Frameworks In An App:**
   https://developer.apple.com/library/archive/technotes/tn2435/_index.html
5. **Apple Technical Note TN3126 — Inside Code Signing: Hashes:**
   https://developer.apple.com/documentation/technotes/tn3126-inside-code-signing-hashes
6. **Apple Technical Note TN3183 — Adding Required Reason API Entries to Your Privacy Manifest:**
   https://developer.apple.com/documentation/technotes/tn3183-adding-required-reason-api-entries-to-your-privacy-manifest
7. **Apple Open Source — `objc4` Runtime Metadata (`objc-runtime-new.h`):**
   https://github.com/apple-oss-distributions/objc4/blob/main/runtime/objc-runtime-new.h
8. **Apple Open Source — `dyld` Chained Fixups (`fixup-chains.h`):**
   https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/fixup-chains.h
9. **Dear ImGui Metal Backend (`imgui_impl_metal.mm`):**
   https://github.com/ocornut/imgui/blob/master/backends/imgui_impl_metal.mm
10. **Tài liệu nội bộ đã đối chiếu trong dự án `ipa_crack`:**
    - `README.md`, `aov-ipa-menu-analysis/SKILL.md`
    - `aov-ipa-menu-analysis/references/native-menu-kit.md`
    - `aov-ipa-menu-analysis/references/native-menu-autoload.md`
    - `aov-ipa-menu-analysis/references/binary-menu-integration.md`
    - `aov-ipa-menu-analysis/references/menu-reconstruction-and-integration.md`
    - `aov-ipa-menu-analysis/references/menu-core-research-v6.md`
    - `aov-ipa-menu-analysis/references/native-menu-features-v8.md`
