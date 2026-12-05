# Hai app demo để kiểm module độc lập

`assets/NativeMenuKit/NMKDemoApp.m` là app UIKit nguyên gốc chỉ có nhãn hướng dẫn
và background. Không có game code, SDK xác thực, tài khoản hoặc API mạng.
`scripts/build_menu_demo.py` compile cùng source này thành hai app device arm64:

| Bản | Bundle ID | Lifecycle |
|---|---|---|
| `NativeMenuDemoLegacy.ipa` | `org.example.NativeMenuDemoLegacy` | AppDelegate/window, không có UIApplicationSceneManifest |
| `NativeMenuDemoScene.ipa` | `org.example.NativeMenuDemoScene` | UIWindowScene/SceneDelegate, có scene manifest |

Cả hai có minimum iOS 13.0. App không tự gọi install core, để autoloader của
framework thực hiện đúng đường được đóng vào IPA mục tiêu. App vẫn tham chiếu
**trực tiếp public class** `NMKMenuController.class` để đưa tên class vào nhãn;
điều này buộc linker kiểm public API framework, thay vì chỉ tin rằng file dylib
đã được tạo. Cả hai nhúng nguyên byte framework đầu vào, gồm `menu.json` và các
resource. App không compile một bản core thứ hai.

## Build

Đầu vào là compiler/linker Darwin, SDK iPhoneOS và framework đã build. Script
không tải công cụ, không dùng certificate, không ký hoặc cài app. Chọn output
directory chưa tồn tại; không đặt output bên trong framework đầu vào.

Ví dụ từ root dự án với toolchain cục bộ đã có:

```sh
python3 -B aov-ipa-menu-analysis/scripts/build_menu_demo.py \
  --clang 'artifacts/toolchains/ios-linux/toolchain/linux/iphone/bin/clang' \
  --sdk 'artifacts/toolchains/ios-linux/sdk/iPhoneOS16.5.sdk' \
  --framework-dir 'artifacts/builds/native-menu-v7-framework-final/NativeMenuKit.framework' \
  --output-dir 'artifacts/builds/native-menu-demo-new-run'
```

Script dùng ARC/blocks, target `arm64-apple-ios13.0`, link UIKit/Foundation và
`-framework NativeMenuKit`, rpath `@executable_path/Frameworks`, unresolved-symbol
error. Sau compile/link, nó kiểm Mach-O executable/device/minimum OS, dependency,
rpath và undefined public class được bind đúng ordinal framework. Sau đóng ZIP,
kiểm CRC, plist, executable và từng resource framework so byte/hash với đầu vào.

Kết quả: hai IPA unsigned, hai compiler log, `demo-verification.json` và sentinel
`COMPLETE.json`. Nếu một bước thất bại, output có thể còn file chẩn đoán hoặc một
variant đã build, nhưng không có COMPLETE; không coi đó là cả hai bản đã hoàn tất.
Script không ghi đè output cũ, framework đầu vào hay IPA của app khác.

## Kết quả thực tế đã có

Lần chạy cục bộ trong `artifacts/builds/native-menu-v7-demo/` dùng framework final
có public exports, SHA-256 binary:
`68140ffe99c6f328b3b2da1f1251fb56dfe7cd827adb2c6d6ed5f046bc26fcc7`.

- Legacy IPA: `f11329bf8c8853aae9aa4fcc6da1ede33f91036daa8ab42c45790dc0ed07b10c`.
- Scene IPA: `5ead2ed4e46af415c367ecf76b15c3a8c614444600e4230de6a8a232e7503298`.

Cả hai đã compile/link native, có dependency `@rpath/NativeMenuKit.framework/NativeMenuKit`,
rpath tương ứng và public class import đúng framework. ZIP CRC và byte framework
đều khớp. Hai executable không có LC_CODE_SIGNATURE; đây là artifact **chưa ký**.
Không có Simulator/iPhone execution hoặc kết quả bubble xuất hiện trong lần kiểm
này.

Một negative test thực tế dùng framework prototype cũ bị ẩn mọi public export đã
thất bại tại linker với `_OBJC_CLASS_$_NMKMenuController` undefined, exit 2 của
script và không tạo IPA/sentinel hoàn chỉnh. Log ở
`artifacts/builds/native-menu-v7-demo-hidden-rejection/legacy-compiler-log.json`.
Điều này chứng minh kiểm consumer-link phát hiện được lỗi mà việc chỉ tạo dylib
hoặc chỉ đặt load command vào IPA chưa chứng minh.

## Thử trên thiết bị để phân biệt module với app mục tiêu

Sau khi ký bằng provisioning phù hợp, mở từng app demo và kiểm:

1. App hiện nhãn Legacy/Scene và tên `NMKMenuController`.
2. Bubble xanh xuất hiện; chạm mở/đóng, kéo và đổi tab.
3. Choice đổi theme UIKit; toggle bật lưới; slider đổi alpha; action hiện info.
4. Đưa nền/mở lại, force-quit/mở lạnh và xoay màn hình; ghi phiên bản iOS, variant,
   kết quả và console stage đã che thông tin cần thiết.

Nếu cả hai demo chạy đúng nhưng app mục tiêu không hiện menu, tập trung vào
window/lifecycle/renderer hoặc các nhánh thoát của app mục tiêu. Nếu legacy và
scene khác kết quả, đó là đầu mối kiểm lifecycle, không phải kết luận tự động.
Nếu demo cũng lỗi, kiểm load/sign/config/lifecycle module trước khi sửa binary
khác. Không đổi quan sát đơn lẻ thành bảo đảm mọi app hoặc mọi chức năng.

Compile, link, kiểm archive, ký, cài, launch và thao tác UI là các mức bằng chứng
riêng. Hai IPA demo cung cấp phép thử độc lập có thể chạy tiếp; chúng không tự
thay thế log hoặc thử nghiệm thiết bị.


## Phản hồi thử trên thiết bị sau khi giao

Người dùng báo ký/cài bằng ESign và xác nhận nút xanh, mở menu, toggle lưới và
slider độ trong đều hoạt động (`user_report`). Liên hệ với Legacy demo dựa trên
artifact vừa được hướng dẫn trong hội thoại; chưa có hash sau ký, model/iOS hoặc
kiểm thiết bị độc lập. Theme, action, cold-launch/persistence, Scene demo và
các IPA game vẫn chưa được xác nhận. Chi tiết: [device observation](demo-device-observation-v7.json).
