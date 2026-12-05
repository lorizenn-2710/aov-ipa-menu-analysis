# Nhúng NativeMenuKit vào IPA có phạm vi sửa rõ ràng

## Kết quả của công cụ

`scripts/embed_native_menu.py` tạo IPA riêng có thêm framework UIKit nguyên
gốc `NativeMenuKit.framework` và một `LC_LOAD_DYLIB` trong executable app.
Framework phải được biên dịch trước; công cụ đóng gói không phải compiler,
công cụ ký, cơ chế cấp quyền hay công cụ khôi phục source.

```text
NativeMenuKit source + menu.json
  → compiler/linker iOS → NativeMenuKit.framework
  → kiểm framework + đúng SHA IPA nguồn
  → append load command vào zero padding có sẵn
  → thêm framework và nâng minimum OS khi cần
  → kiểm CRC/hash mọi member + audit
  → IPA cần ký lại + report + COMPLETE.json
  → ký framework/app bằng workflow phù hợp → thử trên iPhone
```

Công cụ không sửa code xác thực/license, hook game, framework gốc, Unity,
entitlement, bundle ID hoặc profile. Menu mới có thể xây UI và xử lý các
callback do tác giả menu cung cấp; việc thêm UI không tự tạo implementation
gameplay hay làm ứng dụng độc lập khỏi các dependency/xác thực gốc. Nếu app
gốc vẫn có logic thoát do lỗi mạng, cơ chế đó vẫn được giữ.

## Cách dùng

Từ gốc dự án, truyền đúng SHA nguồn và thư mục output chưa tồn tại:

```sh
python3 -B aov-ipa-menu-analysis/scripts/embed_native_menu.py \
  --ipa '/path/authorized-source.ipa' \
  --expected-source-sha256 'SHA256_64_HEX_CUA_NGUON' \
  --framework-dir '/path/NativeMenuKit.framework' \
  --app-root 'Payload/Example.app' \
  --output-dir '/path/new-output-directory'
```

Khi chỉ có một app cấp `Payload`, có thể bỏ `--app-root`. Khi có nhiều app,
phải chọn đúng một root. SHA nguồn là bắt buộc; output không ghi đè thư mục
có sẵn. Giữ path trong dấu nháy khi có khoảng trắng hoặc dấu tiếng Việt.

Framework cần có tên thư mục `NativeMenuKit.framework`, binary
`NativeMenuKit`, Info.plist khai báo `CFBundlePackageType=FMWK`, executable,
bundle identifier hợp lệ và MinimumOSVersion. Binary phải là thin ARM64
`MH_DYLIB`, đúng CPU subtype với executable app, platform iPhoneOS và
`LC_ID_DYLIB=@rpath/NativeMenuKit.framework/NativeMenuKit`. Resource/header/
privacy manifest có thể đi kèm; symlink, special file và Mach-O payload bổ
sung không được chấp nhận. Không tự tải dependency từ mạng.

## Thay đổi được phép và kiểm chứng

**Executable:** chỉ thay hai trường `ncmds`/`sizeofcmds` và ghi thêm command
ở cuối danh sách hiện có, trong vùng byte 0 đã có. Không chèn byte, dời
section/segment, sửa symbol/bind, đổi entry point hoặc viết lại instruction.
Các load command cũ giữ nguyên thứ tự và byte; dependency cũ giữ ordinal,
command mới được append sau chúng. Đường tải dùng trực tiếp:

```text
@executable_path/Frameworks/NativeMenuKit.framework/NativeMenuKit
```

**Plist app:** chỉ nâng `MinimumOSVersion` nếu nó thấp hơn minimum thực tế
của framework mới; không bao giờ hạ. Minimum framework lấy giá trị lớn hơn
giữa plist và load command. Giá trị khác trong plist được giữ về mặt nội
dung, nhưng toàn tệp plist được serialize lại nếu minimum cần thay đổi.

**Framework:** thêm file regular theo snapshot được kiểm. Mọi file nguồn
framework được đọc lại sau khi đóng gói để phát hiện thay đổi giữa chừng.

**Archive:** giữ tên/thứ tự/comment và metadata được chọn của mọi entry gốc;
thêm các file framework ở cuối. So SHA-256 từng member gốc và từng file
mới, CRC toàn archive nguồn/output, source IPA SHA trước/sau. Byte nén ZIP
toàn archive có thể thay đổi khi đóng lại; việc bảo toàn nội dung được kiểm
ở cấp member. Report lưu toàn bộ phép so sánh, không chỉ CRC/kích thước.

## Điều kiện từ chối

- Fat, 32-bit, ARM64 big-endian, CPU subtype khác, executable không phải
  `MH_EXECUTE`, framework không phải `MH_DYLIB`, không chứng minh được
  platform iOS device hoặc active FairPlay marker.
- Load command hỏng/không hỗ trợ; section/segment file range chồng nhau,
  section VM/file mapping mâu thuẫn hoặc protected payload chồng header.
- Không đủ zero padding, có byte khác 0 trong padding, hoặc đã có đường tải
  NativeMenuKit. Không tự dời dữ liệu để ép binary mới vừa header.
- Framework/root/path có symlink, special file, tên trùng sau chuẩn hóa
  case/Unicode, member ZIP không an toàn, encrypted ZIP, vượt ngân sách.
- Framework path đã có trong app, source SHA không đúng, output tồn tại,
  nguồn IPA/framework thay đổi giữa các bước hoặc xác minh output thất bại.

Source ZIP giữ giới hạn của inspector (4 GiB nguồn, 20.000 entry, 2 GiB giải
nén khai báo, 512 MiB/member và giới hạn tỷ lệ nén). Framework tối đa 256
file, 32 MiB/file, tổng 64 MiB. Phạm vi này cố ý hẹp; unsupported không có
nghĩa app hỏng hoặc cần bỏ kiểm tra.

## Chữ ký và ý nghĩa hoàn tất

Chữ ký gốc được giữ nguyên byte nhưng không còn khớp material đã thay đổi.
Framework mới cần ký; app chứa nó cũng cần ký lại với certificate/profile/
entitlement phù hợp. Audit Linux chỉ kiểm các cấu trúc/hash đã hỗ trợ,
không xác minh CMS/trust hay thay thế việc thử cài thiết bị.

Report JSON hoàn chỉnh được publish độc quyền **trước** IPA final; IPA được
publish bằng hard link không ghi đè. `COMPLETE.json` xuất hiện cuối cùng.
Đây là nhiều thao tác độc lập, không phải transaction nhiều tệp. Nếu hết
đĩa/lỗi publish, file `.partial` hoặc report/final chưa đủ bộ có thể còn lại.
Không coi thư mục có vài file hoặc thiếu marker là thành công. Marker chỉ
có nghĩa `complete_static_packaging`, không chứng minh menu đã hiện trên iOS.

## Bản primary thực tế đã đóng gói

Lần thực hiện ngày 2026-12-01 dùng IPA primary gốc, không dùng bản thay đường
khởi tạo lịch sử:

| Mục | Giá trị |
|---|---|
| Source IPA SHA-256 | `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac` |
| Framework binary SHA-256 | `28a9d83b37912c9fedb0b0afe6f338b480347454e5a43e2c0e3e6e12c72b2cf3` |
| IPA trước ký lại SHA-256 | `9a6cf839feca3368359d846c0fae8fb60ad0b546226b3005049512b500f61049` |
| IPA bytes | `237474257` |
| Main executable | `Payload/kgvn.app/kgvn` |
| Load command mới | index `62`, file offset `5480`, dài `96` byte |
| Zero padding có sẵn | `10904` byte, đến first section tại `16384` |
| Dependency cũ | `44`, giữ thứ tự/ordinal; thêm NativeMenuKit ở cuối |
| Entry ZIP | `606` gốc + `5` file framework = `611` |
| Member gốc đổi | executable và `Info.plist`; mọi member gốc khác trùng SHA-256 |
| MinimumOSVersion plist | `10.0` → `13.0.0`; main binary gốc vốn đã khai báo iOS `13.0.0` |

Output ngoài gói skill:

```text
artifacts/builds/primary-native-menu-v7/NativeMenuKit-embedded-resign-required.ipa
artifacts/builds/primary-native-menu-v7/embedding-verification.json
artifacts/builds/primary-native-menu-v7/COMPLETE.json
```

Audit output thấy `27` Mach-O component. Hai lỗi static ở executable app
là `code_page_hash_mismatch` và `signature_special_slot_mismatch`, đúng với
header/plist đã đổi nhưng giữ chữ ký cũ. Framework mới có cảnh báo
`embedded_code_signature_absent`. Các cảnh báo profile/entitlement/legacy
khác phải đọc theo scope trong report; không tự bỏ chúng hoặc tuyên bố app
đã cài được. Chưa có kiểm thử iPhone hoặc chứng thực hash sau ký cho bản này.

Kiểm hồi quy trên fixture tổng hợp:

```sh
cd aov-ipa-menu-analysis/scripts
python3 -B -m unittest test_embed_native_menu -v
```

Các ca gồm bảo toàn dependency ordinal/byte mã, minimum OS chỉ tăng,
source pin, output có sẵn, zero padding/metadata payload, header overlap,
command hỏng, fat/FairPlay/platform/subtype, framework lỗi/symlink/collision,
nguồn thay đổi và lỗi publish ở report/IPA/marker. Fixture là dữ liệu, không
thực thi executable hay instruction.
