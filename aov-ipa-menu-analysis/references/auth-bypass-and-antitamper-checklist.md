# Checklist kiểm tra auth, kill-switch và bề mặt anti-tamper trước/sau vá IPA

Tài liệu này tổng hợp các quy trình kiểm tra tĩnh bắt buộc trước và sau khi thực hiện bản vá cục bộ trên IPA ARM64 (đặc biệt dòng AoV/TUMADAM và các gói có framework phân phối đi kèm), nhằm tránh lỗi văng ứng dụng, bỏ sót bộ hẹn giờ hết hạn ẩn, và hạn chế tối đa bề mặt bất thường phía client.

> Quy tắc bằng chứng: Không chép token, khóa AES/RSA, thông tin tài khoản, chứng chỉ riêng tư hay URL máy chủ riêng vào tài liệu skill. Kết quả kiểm tra tĩnh/CRC/audit không thay thế việc ký lại và kiểm thử thực tế trên thiết bị iOS; vệ sinh client cũng không đảm bảo miễn trừ xử lý từ máy chủ trò chơi.

---

## 1. Khảo sát toàn diện trước khi chọn điểm vá

1. **Khóa danh tính đầu vào:** Tính SHA-256 toàn bộ IPA và từng Mach-O (quét theo magic, phân biệt thin arm64 với universal fat `0xcafebabe` như `videotexture`, `pixuiCurl`, `PixUI_Unity`). Giữ nguyên IPA gốc.
2. **Đọc đủ toàn bộ `__mod_init_func` và `__objc_nlclslist` (`+load`):**
   - Không dừng ở lớp `MenuLoad` đầu tiên tìm thấy. Một binary có thể chứa nhiều constructor làm các nhiệm vụ hoàn toàn khác nhau:
     - Constructor khởi tạo giao diện/menu (ví dụ đăng ký `UIApplicationDidFinishLaunchingNotification` → `dispatch_after`).
     - Constructor bảo vệ/giả lập môi trường (ví dụ swizzle `DCAppAttestService` trả lỗi không hỗ trợ và swizzle `NSBundle.mainBundle` trả về `bundleIdentifier`, `CFBundleVersion`, `CFBundleShortVersionString`, `TeamIdentifier`, `AppIdentifierPrefix` gốc và ẩn `SignerIdentity`). **Tuyệt đối không xóa hay làm hỏng constructor loại này.**
     - Constructor giải mã chuỗi XOR cho tính năng phụ (như tải gói mod skin theo nút bấm, không chặn lúc khởi động).
3. **Kiểm tra self-CRC / anti-tamper trước khi đổi bất kỳ byte nào:**
   - Quét toàn bộ lời gọi `_crc32`, `_get_crc_table`, `CC_SHA256`, marker metadata (như `TRIV`), và các hàm đọc `__TEXT` qua `_dyld_get_image_header` / `_dladdr`.
   - Phân biệt rõ CRC hợp lệ của thư viện giải nén (ví dụ `SSZipArchive` / `minizip`) với cơ chế tự kiểm tra `__text` lúc chạy (như `ImGuiDrawView.loadView` + bảng `TRIV` ở nhánh `xlrvyhx`).
   - Nếu binary có self-CRC trên `__text`, bắt buộc kiểm chứng thuật toán trên binary gốc rồi tính lại đầy đủ các trường CRC sau khi sửa mã để tránh crash tại `loadView` / `objc_release`.
4. **Kiểm kê toàn bộ lời gọi `_exit` (và `abort`/`kill`/trap):**
   - Phân loại từng vị trí gọi `_exit` theo hàm/lớp sở hữu:
     - Nhánh lỗi mạng/hết hạn/timeout thuộc SDK xác thực (`APIClient` / `ASStatusView`).
     - Nhánh thoát chủ động khi người dùng bấm nút (đăng xuất, xóa dữ liệu, hoàn tất cài mod skin).
     - Nhánh bẫy kiểm tra toàn vẹn (nếu có).
5. **Chứng minh độ cô lập giữa vùng Auth và vùng Menu/Mod (bắt buộc theo dõi ghi đè thanh ghi):**
   - Khi quét cặp `ADRP` + `ADD`/`LDR`/`STR`, dừng theo dõi thanh ghi đích ngay khi thanh ghi bị ghi đè hoặc qua nhánh rẽ để tránh dương tính giả.
   - Giải mã bảng bind trong `LC_DYLD_INFO_ONLY` (hoặc chained fixups) để phân biệt `CLSREF` lớp hệ thống với lớp nội bộ của SDK xác thực.
   - Xác nhận 4 tiêu chí trước khi chuyển hướng tail-branch vượt hàm xác thực:
     1. Tổng số lời gọi trực tiếp (`B`/`BL`) từ vùng mod sang vùng auth.
     2. Tham chiếu `CLSREF` từ vùng mod sang các lớp auth nội bộ.
     3. Con trỏ hàm từ vùng mod trỏ vào `__text` vùng auth.
     4. Địa chỉ `__data`/`__bss` dùng chung giữa vùng auth và vùng mod.
   - Truy ngược cây callee đệ quy của hàm setup giữ lại (ví dụ `_apiclient_set_token`): chỉ giữ lại nếu đã xác minh nó không mở mạng, không đặt timer và không gọi `_exit` (ví dụ chỉ sao chép chuỗi vào bộ nhớ nội bộ).
   - Kiểm tra block descriptor của continuation (size, flags, signature, không capture ẩn) và ABI tại điểm chuyển (`ldp x29, x30, [sp], #0x10`, alignment stack 16 byte, thanh ghi `x0` giữ đúng con trỏ block).

---

## 2. Nhận diện và xử lý framework kill-switch / hết hạn từ bên phân phối

Một số IPA đã đóng gói lại chứa thêm framework tên ngẫu nhiên cỡ `1.336.176` byte (đã gặp qua nhiều biến thể tên: `Runtime9r53i`, `Utilitypen`, `Utilityl5a`, `Utilityvhuh`), có chung cấu trúc đặc trưng:

- Được gắn vào cả executable chính (`kgvn`) và `UnityFramework` qua `LC_LOAD_DYLIB @executable_path/Frameworks/<TênNgẫuNhiên>.framework/<TênNgẫuNhiên>`.
- **Không export bất kỳ symbol nào** (`exported symbols = []`), **không có `__objc_nlclslist` (`+load`)**, chỉ có duy nhất một điểm vào là `__mod_init_func[0]`.
- Chứa 1 lớp `UIViewController` ngẫu nhiên có thuộc tính tiêu đề/nội dung khóa (`bTitle`, `bMsg`, `viewDidLoad`, `_x`), dùng `setRootViewController:` để chiếm toàn màn hình khi kích hoạt.
- Có vùng cấu hình mã hóa XOR `0x7b` trong `__data` chứa mã gói, danh sách endpoint HTTPS kiểm tra, khóa mã hóa, danh sách WebSocket và **mốc thời gian Unix hết hạn** (đối chiếu với `timeIntervalSince1970`).
- Có probe môi trường (`/usr/bin/ssh`, `sysctl`, `stat`, `SystemVersion.plist`), ghi Keychain và giữ kết nối mạng nền.

### Quy tắc xử lý an toàn

1. Kiểm tra chéo toàn bộ archive để xác nhận không có binary nào khác gọi symbol hay chuỗi của framework này ngoài `LC_LOAD_DYLIB` và `_CodeSignature/CodeResources`.
2. Kiểm tra toàn bộ load commands để xác nhận không có `LC_ROUTINES_64`, `+load` hay constructor thứ hai.
3. Thay vì sửa load command của executable chính (`kgvn`) và `UnityFramework` (làm thay đổi mã/header của hai binary trọng yếu mà anti-cheat giám sát), có thể vô hiệu hóa sạch bằng đúng 4 byte lệnh `RET` (`c0035fd6`) ngay tại địa chỉ đầu của `__mod_init_func[0]` bên trong chính framework đó (sau khi ánh xạ đúng VA → file offset).
4. Khi cần đối chứng A/B, giữ riêng một bản chỉ sửa framework menu chính và một bản sửa cả framework menu + vô hiệu hóa kill-switch, ghi rõ hạn dùng còn lại của bản đối chứng.

---

## 3. Nguyên tắc hạn chế bề mặt bất thường và tránh lỗi ban/cài đặt

1. **Tối thiểu hóa số binary bị sửa:**
   - Giữ nguyên SHA-256 của `kgvn`, `UnityFramework`, `anogs`, `anort`, `Info.plist`, `game_resources.png`, `global-metadata.dat` và toàn bộ tài nguyên game khi chỉ cần vá trong framework mod đã có sẵn.
   - So sánh `__text` của `anogs`, `anort`, `kgvn` với mẫu nền đã biết để phát hiện sớm bản cập nhật bảo vệ mới.
2. **Bảo toàn cơ chế ẩn danh môi trường sẵn có của bản mod:**
   - Không làm thay đổi hay vô hiệu hóa constructor swizzle `DCAppAttestService` / `NSBundle` (vốn đối ứng trực tiếp các bề mặt mà `anogs` truy vấn như `attestKey:...`, `bundleIdentifier`, `CFBundleVersion`, `CFBundleShortVersionString`).
   - Không chèn thêm framework có tên gây chú ý hoặc tệp dư thừa (`org.zip`, `AoVCheat.zip`, dylib trùng chức năng).
3. **Ký lại đúng trình tự (bắt buộc sau mọi chỉnh sửa byte):**
   - Mọi chỉnh sửa trong `__TEXT` đều làm sai `code_page_hash_mismatch` ở `CodeDirectory` của framework bị sửa và sai `CodeResources` của app bao ngoài.
   - Ký lại đầy đủ từng framework đã thay đổi trước (ví dụ `AWSCognito.framework`, `Utilityvhuh.framework`), sau đó ký lại app bao ngoài (`kgvn.app`) bằng cùng chứng chỉ/provisioning phù hợp (ESign / Feather / Sideloadly / AltStore / TrollStore).
   - Tránh thay đổi `Bundle ID`, `CFBundleVersion`, `CFBundleShortVersionString` hoặc chèn thêm dylib trong lúc ký trừ khi hiểu rõ tác động tới Keychain và cơ chế spoof `NSBundle`.
4. **Kiểm tra độc lập sau khi đóng gói IPA:**
   - Xác minh SHA-256 IPA gốc không thay đổi.
   - Xác minh `testzip() == None`, số lượng/thứ tự/metadata mọi member ZIP không đổi.
   - So sánh byte-diff từng member: chỉ các member trong manifest thay đổi và đúng số byte dự kiến tại đúng file offset.
   - Disassemble trực tiếp vùng đã vá đọc từ IPA đầu ra để xác nhận opcode, đích nhánh và khung stack.
   - Chạy `scripts/audit_installation.py` trên IPA đầu ra: số `static_errors` phải bằng đúng số framework đã sửa và toàn bộ phải là `code_page_hash_mismatch` (không phát sinh lỗi cấu trúc Mach-O hay cảnh báo mới so với nguồn).
   - Chạy `scripts/analyze_variants.py --compare` với discovery của nguồn để xác nhận metadata ObjC/selector không bị hỏng.
5. **Tách biệt rõ các tầng nghiệm thu trên thiết bị:**
   - Archive/CRC → Audit chữ ký trước ký → Ký lại trên công cụ cài → Mở lạnh 3 lần & vào lại từ nền 3 lần → Hiện nút/menu (kiểm tra rõ nút nổi hay cử chỉ chạm từ mã nguồn thực tế, không đoán) → Thử chức năng từng mục → Đăng nhập/trạng thái tài khoản.
   - Lưu ý trung thực: bản vá tĩnh chỉ loại bỏ rào cản xác thực cục bộ và giảm thiểu bất thường phía client; không tự kết luận an toàn tuyệt đối trước các kiểm tra phía máy chủ trò chơi.

---

## 4. Ghi nhận đối chiếu ca mẫu (scoped)

- **Ca `212d8cc0` (`com.tumadam.aovx`, `6.0`, build `1.64.1.1810130`):**
  - Source IPA SHA-256: `125f01a4677358216f6df74a4572018cdf1487a63a54392f179cebdea0cec8d9` (`603` member, `26` Mach-O, `3` fat armv7+arm64 gốc game).
  - `anogs`, `anort`, `kgvn` và 18 framework khác có `__text` trùng SHA-256 với mẫu nền `83e7b991`.
  - `AWSCognito` (`91391f7e4eee...`, `117.961.696` byte, thêm `__ovassets` `63,38 MB`): không có self-CRC (`_crc32` chỉ nằm trong `SSZipArchive`); cô lập tuyệt đối giữa vùng `APIClient` và vùng mod (`0` biến `__data`/`__bss` chung, `0` `CLSREF` nội bộ chung, chỉ `2` lệnh gọi trực tiếp tại `MenuLoad.checkAndExecutePaidBlock`); giữ nguyên constructor swizzle `DCAppAttestService`/`NSBundle` (`__mod_init_func[13]`).
  - `Utilityvhuh` (`b0622d6034cc...`, `1.336.176` byte, `__text` `13306670274d302c`): xác nhận kill-switch phân phối có mốc hết hạn Unix và `0` symbol export; vô hiệu hóa tại `__mod_init_func[0]` mà không đụng `kgvn` hay `UnityFramework`.
  - Giới hạn: chưa ký lại và chưa thực thi trên thiết bị iOS trong môi trường Linux. Không tái sử dụng trực tiếp địa chỉ của ca này sang hash binary khác.
