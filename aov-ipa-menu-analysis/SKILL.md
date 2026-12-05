---
name: aov-ipa-menu-analysis
description: Phân tích cấu trúc menu trong IPA/Mach-O, so sánh các họ native/ImGui, lần UI–state–handler và xây framework UIKit tùy chỉnh và tích hợp vào source host hoặc IPA ARM64 có header padding phù hợp. Dùng khi nghiên cứu menu IPA, nâng skill, thiết kế menu hoặc chẩn đoán tích hợp; giữ riêng metadata, mã đã đọc và hành vi thiết bị.
---

# Nghiên cứu và xây menu iOS từ bằng chứng IPA

Làm việc bằng tiếng Việt trừ khi người dùng yêu cầu khác. Yêu cầu hiện tại quyết định kết quả: nghiên cứu, chẩn đoán, xuất cấu trúc, xây menu mới, tích hợp vào host hoặc cập nhật skill. Không suy ra yêu cầu tạo IPA từ prompt hay quyền được lưu trong hồ sơ cũ. Tiếp tục trong quyền đã có của phiên hiện tại, không hỏi lại chỉ vì chuyển công cụ.

## Chọn workflow và đọc đúng tài liệu

Khi tiếp phiên nghiên cứu hoặc làm tác vụ nhiều bước, đọc
[điều phối phiên](references/research-session.md) trước để chọn chế độ và
khôi phục checkpoint. Tài liệu này dùng chung cho các nhánh bên dưới;
không thay các quy trình kỹ thuật hoặc tiêu chuẩn acceptance của từng nhánh.

| Kết quả cần làm | Công cụ/tài liệu |
|---|---|
| Kiểm danh tính và tìm component trên IPA mới | `scripts/analyze_variants.py`, [đa biến thể](references/variant-analysis.md) |
| Xuất lớp, type, property, ivar, category và phạm vi mã | `scripts/export_menu_model.py`, [schema và giới hạn](references/menu-model-extraction.md) |
| Hiểu lõi UI/state và khác biệt native–Metal | [nghiên cứu code v6](references/menu-core-research-v6.md), [consumer/state v7](references/menu-state-consumers-v7.md), [mô hình tái dựng/tích hợp](references/menu-reconstruction-and-integration.md) |
| Nghiên cứu layout/code UI gốc | `scripts/inspect_menu_layout.py`, [bằng chứng layout](references/original-menu-layout-v8.md) |
| Thêm chức năng bằng native handler riêng | [registry và feature source](references/native-menu-features-v8.md), `NMKFeatureRegistry.h/.m` |
| Dựng UI study từ catalog đã xác minh | `scripts/create_menu_study.py`; chỉ dùng với component cùng hash catalog |
| Renderer/picker/text/style của v8 | [renderer v8](references/native-menu-renderer-v8.md) |
| Làm menu mới, đổi tab/điều khiển/nội dung | `scripts/prepare_native_menu.py`, [NativeMenuKit](references/native-menu-kit.md), `assets/NativeMenuKit/` |
| Tham khảo NSMOD/3105, kết hợp native UI với nghiên cứu hotfix | [native và hotfix NSMOD](references/nsmod-native-and-hotfix.md); mẫu code `NMKStudyFeatures.m` cùng config/manifest study |
| Đọc quy trình nhiều runtime, đối chiếu tài liệu và lịch sử thay đổi | [quy trình đã đối chiếu nguồn](references/cross-runtime-workflow.md): Unity AOT/stripping, InjectFix, Apple framework, Android ABI và phạm vi kiểm chứng |
| Kiểm operand ARM64, register/call semantics trước khi tin decoder | [hợp đồng decoder](references/arm64-decoder-contracts.md), `scripts/inspect_arm64_operands.py`; chỉ đọc range đã xác định, không thực thi |
| Build/link framework và module tự khởi tạo | `scripts/build_native_menu.py`, [autoload](references/native-menu-autoload.md) |
| Thêm module vào IPA ARM64 đã xác minh | `scripts/embed_native_menu.py`, [tích hợp binary](references/binary-menu-integration.md) |
| App thử sạch cho legacy/scene | `scripts/build_menu_demo.py`, [demo](references/native-menu-demo.md) |
| Chẩn đoán cài/chạy/chữ ký/dependency | `scripts/audit_installation.py`, [lỗi cài đặt](references/installation-and-failures.md) |
| Tổng hợp evidence/acceptance cho IPA | `scripts/review_case.py`, [workflow](references/workflow-and-acceptance.md) |
| Tra menu primary lịch sử | [menu guide](references/menu-guide-vi.md), `menu-catalog.json`, `menu-structure.json`, `menu-state.json` trong references |
| Tra kết quả nguồn, mạng, metadata, helper cũ | [manifest](references/evidence-manifest.json), [ghi chú v5](references/historical-case-notes-v5.md) |
| Tái tạo primary lịch sử khi được yêu cầu đúng scope | [quy trình riêng](references/startup-and-testing.md); không dùng địa chỉ đó cho họ khác |
| Kiểm tra auth, kill-switch phân phối và bề mặt anti-tamper trước/sau vá | [checklist auth & anti-tamper](references/auth-bypass-and-antitamper-checklist.md); tách tự kiểm CRC, độ cô lập auth–mod, framework kill-switch `1.336.176` byte và quy tắc ký lại |

## Nghiên cứu một IPA mới

1. Kiểm package bằng `python3 scripts/validate_package.py`. Validator kiểm inventory/hash, không chứng thực nguồn gốc, không chạy lại test lịch sử.
2. Tính SHA-256 cho mọi đầu vào, loại trùng theo hash; xác định top-level app và slice. Quét Mach-O theo magic, không chọn AWSCognito chỉ vì tên. Nếu nhiều app dùng `--app-root`.
3. Dùng discovery chọn member, rồi exporter với member và class filter cụ thể. Với họ chưa biết, xem danh sách lớp đã đọc và chọn filter từ bằng chứng, không coi thiếu tên quen là không có menu.
4. Lập đồ thị `host lifecycle → renderer/UI → control → handler → state store → feature consumer`. Ghi mỗi cạnh là metadata, code_reference, inferred, user_report hoặc unknown. Theo một điều khiển tới nơi tiêu thụ giá trị; dừng ở đoạn chưa resolve thay vì tự viết tiếp câu chuyện.
5. Tách tám vấn đề: danh tính binary, cấu trúc UI, lifecycle/input, state/migration, provider/assets, feature adapter, xác thực, packaging/signing. Một callback hay nhãn không chứng minh các lớp còn lại hoạt động.
6. Dùng khoảng hàm có căn cứ và hash đúng slice khi đọc code. Function-start limit/encoded pointer/category chưa giải phải giữ partial/unsupported/null. Nhánh trực tiếp quét lexical không phải callgraph đầy đủ; indirect call, block capture và ObjC dynamic dispatch cần phân tích thêm.
7. Nếu cần lấy binary để nghiên cứu, giữ nguyên byte/hash và dependency. Component gộp menu, mạng và logic khác không trở thành menu độc lập chỉ vì đã chép nó ra ngoài. Không dump chuỗi tự do, key, token hoặc credential.

## Xây menu có thể tùy chỉnh

Dùng kiến trúc schema → renderer → state → host feature adapter trong NativeMenuKit. Mẫu có năm tab minh họa nhưng schema nhận 1–8 tab và năm loại điều khiển (toggle, slider, choice, action, text); số tab, tên và tính năng không bị khóa theo Aov. Renderer là mã nguyên gốc, không phải source đã khôi phục từ binary.

```sh
python3 scripts/prepare_native_menu.py --config assets/NativeMenuKit/menu.example.json --check-only
python3 scripts/prepare_native_menu.py --config /path/custom-menu.json --output-dir /path/new-menu-sources
```

Có thể thêm `--target-ipa /path/app.ipa` để ghi prerequisites từ target thực tế. Công cụ chỉ chuẩn bị source/config và assessment; không build, ký hoặc chèn code vào IPA. Namespace và ID là hợp đồng với adapter: đổi nhãn không đổi ID; đổi ý nghĩa/type/default cần review state/migration. Không tự biến option UI thành chức năng game.

Có hai đường tích hợp. Với source host, compile/link source hoặc framework, host gọi install và nối API của app. Với IPA-only, v7 có module gốc + autoloader công khai và embedder giới hạn thin ARM64 iOS, `cryptid=0`, padding header đủ và hoàn toàn zero. Embedder pin SHA nguồn, append dependency để giữ ordinal, không dịch section/sửa code game hay xác thực. Nguồn không phù hợp phải dừng với lý do, không ép chạy hoặc tắt kiểm tra. Không dùng đồng thời autoload và explicit host install cho cùng menu.

```sh
python3 scripts/build_native_menu.py --clang /path/clang --sdk /path/iPhoneOS.sdk --config assets/NativeMenuKit/menu.embedded-example.json --output-dir /path/new-framework-build
python3 scripts/embed_native_menu.py --ipa /path/input.ipa --expected-source-sha256 HASH_64_HEX --framework-dir /path/new-framework-build/NativeMenuKit.framework --output-dir /path/new-ipa-output
```

V8 dùng registry generic: default factory có 12 handler thật; custom factory mẫu có bốn ID khác mà không sửa loader. Muốn thêm chức năng, viết native handler và khai báo ID/type trong manifest, rồi dùng cặp `--features-source`/`--features-manifest`. `--adapter-source` vẫn là đường nâng cao thay toàn bộ bootstrap và không kết hợp với cặp feature flags. JSON chỉ cấu hình UI/data, không chứa code/selector để thực thi. Native kit generic vẫn nhận callback riêng cho source host.

```sh
python3 scripts/build_native_menu.py --clang /path/clang --sdk /path/iPhoneOS.sdk --config assets/NativeMenuKit/menu.custom-features-example.json --features-source assets/NativeMenuKit/NMKCustomFeatures.example.m --features-manifest assets/NativeMenuKit/features.custom-example.json --output-dir /path/custom-framework
```

Menu item enabled phải có ID/type khớp manifest và registration thực tế trong binary. Disabled item có thể không có handler, không restore và không callback; ghi rõ chức năng chưa có. Không trình bày nút disabled/placeholder là feature game đã port. Registry restore theo thứ tự config, không chạy lại actions; handler kiểm điều kiện trước khi thay đổi và trả accepted/declined. Tác vụ dài dùng queue/API phù hợp của host, quay về main thread cho UI; accepted không tự chứng minh tác vụ async đã hoàn tất.

Appearance hỗ trợ system, compact-dark và primary-study. Primary-study dùng geometry/palette đã lần trong primary; không ép gọi nó pixel-identical khi font/icon/provider hoặc ảnh tham chiếu còn thiếu. Ô nhập text là single-line có giới hạn, choice có tìm kiếm đến 256 mục, panel/bubble kéo được, offset tab giữ trong phiên. Quyền và API của app vẫn quyết định native handler có thể thực hiện hiệu ứng gì; menu không tự cung cấp API mà host không có. [Tích hợp binary](references/binary-menu-integration.md) ghi rõ signing và marker hoàn tất. Menu module đã build/link và IPA đóng được chỉ chứng minh hai lớp đó, chưa phải dyld/UI/runtime thành công. Framework/app phải được ký phù hợp trước khi cài; không yêu cầu hoặc tìm khóa ký riêng của người dùng.

## Kiểm chứng và đầu ra

- Source generation, compilation/link, signature/profile/trust, device installation, menu interaction và từng feature là các acceptance riêng. Chỉ đánh dấu phần đã có bằng chứng tương ứng.
- Chuỗi hay lớp hiện diện không chứng minh chúng được thực thi. `cryptid=0` không chứng minh mọi tài nguyên đã giải mã; metadata IL2CPP không phải C# source. [Báo cáo v6](references/menu-v6-validation.json) giữ snapshot source-only trước đó; [kiểm chứng v7](references/menu-v7-validation.json) giữ kết quả build và user reports scoped; [v8](references/menu-v8-validation.json) ghi registry, UI reconstruction và các build mới. User report v7 không tự xác nhận renderer/registry v8.
- Native build/link đã thực hiện trên Linux với clang/Darwin linker và iPhoneOS SDK; Xcode là đường build khác. Chạy XCTest/native UI trên Simulator hoặc iPhone vẫn cần môi trường tương ứng; Python fixture pass không thay thế việc đó. Không tự thay Bundle ID/Team, xóa app, upload IPA hoặc thu khóa ký.
- Khi sửa skill, cập nhật inventory/byte/hash trong manifest, chạy các regression liên quan rồi toàn bộ suite khi thay đổi xuyên module. Dùng independent forward-test nếu đủ phức tạp, kiểm trên case mới và ghi outcome quan sát thật.
- Giữ bằng chứng cũ theo scope. Kết quả primary không truyền sang A/B, mẫu mới hoặc lần ký mới. Nguồn/hash không đổi cũng không biến phản hồi thiết bị cũ thành kiểm chứng hiện tại.
- Khi giao nghiên cứu, nêu phát hiện, file bằng chứng, công cụ/source mới, cách dùng, test đã chạy và việc chưa hoàn thành. Không dùng “bóc tách hoàn toàn”, “đã chèn thành công” hoặc “mọi IPA” khi còn method/provider/feature chưa giải hay thiếu build/device test.

Đầu ra chia sẻ chỉ gồm tệp được chọn trong manifest; loại IPA, binary mẫu, cache, toolchain/SDK và thông tin ký riêng tư. Bản copy component gốc để phân tích nằm ngoài package, không được gọi là menu đã tách standalone. Cập nhật gói tại dự án này, không tự cài skill toàn máy.
