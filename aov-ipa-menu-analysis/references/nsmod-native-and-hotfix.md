# Nghiên cứu kết hợp native menu và hotfix NSMOD

## Lời làm rõ của người dùng

Ngày 02.12.2026: NSMOD chỉ là mẫu tham khảo; người dùng chưa áp dụng nó vào app
nào. Lần ban ngay khi đăng nhập đến sảnh là xlrvyhx/V2. Không dùng nội dung NSMOD
để giải thích nguyên nhân lần ban đó. Người dùng muốn nghiên cứu cả hai kiến trúc,
viết code và hướng dẫn tái sử dụng trong skill.

## Hai đường, một hợp đồng chức năng

| Lớp | NativeMenuKit có source | NSMOD đã phân tích tĩnh |
| --- | --- | --- |
| Đóng gói | Framework Mach-O ARM64 cùng JSON | Container 3105 có bốn resource thay thế |
| Nạp | dyld + lifecycle UIKit | Game đọc resource rồi nạp hotfix InjectFix |
| Giao diện | UIKit renderer do dự án viết | HeroSkin_2 chứa nhãn menu/nút nổi; chưa dựng đủ callgraph |
| State | Namespace UserDefaults của module, có kiểm kiểu | Có chuỗi khóa state; chưa xác minh default/restore/consumer |
| Callback | Native registry, ID/type và handler có source | Fix map + thân VM; bảng extern không đủ để chứng minh caller |
| Chức năng | Chỉ những handler thực sự được compile | Chưa chứng minh từng tính năng hoạt động bằng trace thiết bị |

Kết hợp ở cấp thiết kế `control → typed state → feature adapter`, không nối file
hay copy bytecode giữa hai runtime. Đối với mỗi feature định port, lập bảng: ID,
type, default, nơi lưu, callback, consumer, preconditions, rollback và bằng chứng.
Giữ unknown nếu chưa lần được. Nhãn `ESP`, `AIM` hoặc chuỗi tên hàm không cung cấp
source implementation, API hợp lệ, layout bộ nhớ hay tương thích build.

Với host có source/API thích hợp, adapter nối registry vào API đó; compile một
factory duy nhất. Với hotfix, cần đúng assembly/type/method, bridge, ID map và VM
opcode của game thực cài. Không lấy opcode/địa chỉ từ nghiên cứu phiên bản cũ để
áp trực tiếp cho 1.64.1. Không biến extern-method table thành callgraph; cần phân
tích thân hàm và các nhánh trước khi mô tả hành vi runtime.

## Bằng chứng NSMOD đã có

Mẫu SHA-256:
`6d1f88eea6e2d0f877336d72ad61d2f340cd5a845c6823e95c517e2dd5c661d5`.
3105 schema 9; bốn rule nhắm `com.garena.game.kgvn`, thay
`Documents/Resources/1.64.1/Thanos/HeroSkin_{1,2,3,4}.bytes`.
Cả bốn qua xác thực container/digest, giải mã resource và parse InjectFix đến EOF.
Số thân hàm: 36/2909/1/1; số fix-map: 25/8/1/1, không phải số thay đổi so với gốc.
HeroSkin_2 có chuỗi NSMODVIP và các nhóm menu, HeroSkin_1 có liên kết hàm vào sảnh.

Kiểm lại sâu hơn: đã lập chỉ mục hash/offset từng VM body. HeroSkin_2 có 243160
instruction record nhưng chỉ 8 fix-map trực tiếp, không phải 2909 feature hay
2909 thay đổi đã xác nhận. Bốn tên assembly bridge đều xuất hiện trong khai báo
ScriptingAssemblies của hai IPA; tên khớp không xác nhận version, signature,
IDMAP/wrapper hoặc VM opcode. Hash body giống nhau chỉ có ý nghĩa cùng byte;
ngữ nghĩa còn phụ thuộc bảng tham chiếu. Xem `KIEM-CHUNG-CO-CHE.md` và
`hotfix-body-index.json` trong artifact case để tiếp tục từ cạnh có chứng cứ.

Artifact gốc, bảng và parser nằm tại
`/home/phuc/Bản tải về/ipa_crack/artifacts/nsmod-3105-20261202/`.
Không sao chép password hoặc nội dung nhạy cảm vào skill. Chữ ký IPA không bao
phủ trạng thái resource tải về trong Documents; so sánh cùng build và hotfix
revision trước khi quy nguyên nhân cho một thay đổi.

Nguồn định dạng đã đối chiếu:

- [3105 codec, commit đã pin](https://github.com/YangJiiii/3105/blob/a72617ed4c764a65d8aac1e91aca95231e72a2cb/ThreeOneOSFive/helpers/PatchPackageCodec.swift).
- [Tencent InjectFix loader](https://github.com/Tencent/InjectFix/blob/5ba42eb8f63fe37134a3c78690f97d8425e13588/Source/VSProj/Src/Builder/FileVirtualMachineBuilder.cs).
- [Nghiên cứu trực tiếp AoV 1.60.1.9](https://tien0246.github.io/post/aov/): chỉ là
  manh mối định dạng; mẫu hiện tại được kiểm riêng padding/length/magic.

## Code đầu tiên có thể build

Trong `assets/NativeMenuKit/`:

- `NMKStudyFeatures.m`: năm handler có source cho nội dung/ẩn hiện/alpha bảng
  trạng thái, tăng và đặt lại bộ đếm. Mọi view thuộc module, cleanup theo context.
- `menu.study-example.json`: hai tab, năm control, namespace riêng.
- `features.study-example.json`: hợp đồng ID/type tương ứng.

Đây là implementation UI/state để kiểm đường tích hợp, chưa phải port chức năng
game của NSMOD. Bộ đếm thuộc session; nội dung, visible và alpha được lưu qua
core state. Action không tự chạy khi restore. Không bật chức năng khi chỉ đọc JSON.

Từ gốc repository, dùng output mới cho mỗi lần chạy:

```sh
python3 -B aov-ipa-menu-analysis/scripts/prepare_native_menu.py \
  --config aov-ipa-menu-analysis/assets/NativeMenuKit/menu.study-example.json \
  --check-only

python3 -B aov-ipa-menu-analysis/scripts/build_native_menu.py \
  --clang artifacts/toolchains/ios-linux/toolchain/linux/iphone/bin/clang \
  --sdk artifacts/toolchains/ios-linux/sdk/iPhoneOS16.5.sdk \
  --config aov-ipa-menu-analysis/assets/NativeMenuKit/menu.study-example.json \
  --features-source aov-ipa-menu-analysis/assets/NativeMenuKit/NMKStudyFeatures.m \
  --features-manifest aov-ipa-menu-analysis/assets/NativeMenuKit/features.study-example.json \
  --output-dir artifacts/builds/nsmod-native-study-v1

python3 -B aov-ipa-menu-analysis/scripts/build_menu_demo.py \
  --clang artifacts/toolchains/ios-linux/toolchain/linux/iphone/bin/clang \
  --sdk artifacts/toolchains/ios-linux/sdk/iPhoneOS16.5.sdk \
  --framework-dir artifacts/builds/nsmod-native-study-v1/NativeMenuKit.framework \
  --output-dir artifacts/builds/nsmod-native-study-demo-v1 \
  --app-prefix PhucMenuStudy
```

Khi được yêu cầu chèn vào một IPA cụ thể, pin đúng source SHA và dùng
[embedder đã có](binary-menu-integration.md), không chèn thêm vào V2 chỉ vì V2
được nhắc trong lịch sử ban. Kiểm prerequisites, nguồn và mọi member đổi; đầu ra
cần ký lại. Giữ riêng compile/link, packaging, ký, cài, UI và chức năng thiết bị.
Không gọi việc tạo framework là bằng chứng hết ban hoặc tương đương NSMOD.

### Kết quả lần build 02.12.2026

- Schema: hai tab, năm control enabled, năm handler đã khai báo tương ứng.
- Framework compile/link thành công; SHA-256 binary:
  `776a80993a353c29e29d137f9d545dce174c92d2d13ca5c1f5d2467790f7844d`.
- App thử legacy:
  `artifacts/builds/nsmod-native-study-demo-v1/PhucMenuStudyLegacy.ipa`, SHA-256
  `5308d9050a9a0ee28a187487fa68b8887cac5517efe3fcb3883d408fa893e1f7`.
- App thử scene:
  `artifacts/builds/nsmod-native-study-demo-v1/PhucMenuStudyScene.ipa`, SHA-256
  `20798885ef3f2933339cc64957b2548c1095f8e3a8597a05a468a889b4acad98`.
- Xem `native-build.json`, `compiler-log.json` và `demo-verification.json` trong
  các thư mục build. Chưa ký, chưa chạy XCTest/iOS, chưa chèn vào IPA game.

## Điều còn phải nghiên cứu

Khi tham khảo script/bảng offset Android để viết cho IPA, đọc
[bài học từ bộ Zelow](android-zelow-reference.md). Bộ đó không có binary để kiểm
offset và chứa khoảng cách giữa banner thành công, verification và runtime test.

Đối với chẩn đoán không hiện menu/văng/callback không chạy và bộ tính năng module
V2, đọc [ma trận lỗi và kiểm chứng](menu-failure-matrix.md). Giữ riêng rủi ro suy
ra từ code, lỗi static đã xác nhận và lỗi thiết bị đã tái hiện.

Đã tra và đối chiếu nguồn, phát hiện numeric enum khác mẫu và giới hạn hiển thị
lời gọi/generic trong parser tham khảo. Đọc [kiểm chứng decoder](injectfix-decoder-validation.md)
trước khi dùng một disassembly để khẳng định đường UI/state/callback của NSMOD.

Chưa có baseline hotfix chính thức cùng revision, chưa decode đủ VM và chưa có
runtime trace. Đồ thị menu NSMOD/state/consumer còn thiếu; không tự điền bằng
phỏng đoán. Nghiên cứu tiếp phải tạo thêm cạnh có chứng cứ hoặc một phép đối chiếu
cụ thể, thay vì chỉ lặp tìm chuỗi. Khi thêm bài học, cập nhật manifest đúng các
file đã đổi và chạy validator; không cập nhật hash để che lỗi ngoài phạm vi.
