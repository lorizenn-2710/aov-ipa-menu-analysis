# Hồ sơ phân tích tĩnh IPA Aov / TUMADAM (2026-11-30)

Thư mục này tập hợp trọn bộ **skill phân tích tĩnh**, **manifest bằng chứng đã kiểm chứng hash** và **tổng hợp kết quả nghiên cứu trên Linux** cho 4 tệp `.ipa` đầu vào. Gói này chỉ dùng để đọc, kiểm kê và đối chiếu bằng chứng; **không** chứa tệp nhị phân IPA, token truy cập, URL máy chủ bên ngoài hay bản dựng sửa đổi.

---

## 1. Cấu trúc thư mục

```text
/home/phuc/Bản tải về/ipa_crack/
├── README.md                                        # Tệp tổng hợp & điều hướng này
└── aov-ipa-menu-analysis/                           # Bản sao sạch gói skill (không gồm .git / __pycache__)
    ├── SKILL.md                                     # Quy trình, phân loại bằng chứng và kết quả cập nhật mới nhất
    ├── README-vi.txt                                # Hướng dẫn dùng skill (Codex / AI khác)
    ├── scripts/
    │   └── inspect_ipa_menu.py                      # Trình kiểm kê Mach-O & menu chỉ đọc (Python stdlib)
    └── references/
        ├── evidence-manifest.json                   # Manifest hash, địa chỉ VM, bằng chứng lỗi/tài nguyên/helper
        ├── menu-guide-vi.md                         # Tổng quan 5 tab menu của mẫu lịch sử (MAIN, AIMBOT, MODSKIN, AUTO, MACRO)
        ├── menu-catalog.json                        # Danh mục nhãn/trang menu của primary_source
        ├── menu-structure.json                      # Cấu trúc lớp/selector/handler menu
        ├── menu-state.json                          # Khóa cấu hình & đường đọc/ghi trạng thái menu
        ├── startup-and-testing.md                   # Luồng khởi tạo UI & điều kiện/giới hạn kiểm thử
        ├── IPA-components-vi.txt                    # Kiểm kê 26 binary Mach-O & container trong mẫu 83e7b991
        ├── coverage.json                            # Độ phủ phân tích menu định lượng
        └── package-validation.json                  # Tóm tắt kiểm tra tính hợp lệ của gói skill
```

---

## 2. Danh tính 4 IPA đã xác minh SHA-256 & tính toàn vẹn ZIP

| Nhóm | Tên tệp gốc | IPA SHA-256 | Kích thước (byte) | Mục ZIP (`testzip`) | Binary menu/auth trọng tâm |
|---|---|---|---|---|---|
| **Nhóm A** | `389164e3-5210-454c-8764-4fdd02b3f652.ipa` & bản ` (1).ipa` | `06a3aa107a6ad81ad28d266f3c256797c2f877fafea05808ab99d22ae5ee998d` | `234.264.443` | `418` tệp, `188` thư mục, `606` mục (`None`) | `AWSCognito` (`ace51eb2...`, `41.919.040` byte, `57` lớp ObjC); `Utilitypen` (`31e0c64f...`, `1.336.176` byte) |
| **Mẫu lịch sử (`primary_source`)** | `83e7b991-1ee4-4da6-a42a-64ed61f3bed0.ipa` | `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac` | `237.437.098` | `418` tệp, `188` thư mục, `606` mục (`None`) | `AWSCognito` (`d318cade...`, `46.495.776` byte, `82` lớp ObjC); `Runtime9r53i` (`6d072d97...`, `1.336.176` byte) |
| **Nhóm B** | `74901f8a-c448-4cd4-b2ee-c237275dd933.ipa` | `5c311bf27320e7b7b016d00b359e897bcd15342ea8afdee691d32601f01bdc82` | `474.855.286` | `566` tệp, `219` thư mục, `785` mục (`None`) | `AWSS3` (`eaf3320a...`, `75.907.744` byte, ImGui/Metal); `AWSCognito` (`1fc5c51e...`, `466.560` byte); `Service1zyuy` (`946c736d...`) & `Supportqvm` (`f6e5587c...`) |

> Quy tắc phạm vi: Mọi địa chỉ `unslid_vm_address` và bảng menu trong [menu-catalog.json](aov-ipa-menu-analysis/references/menu-catalog.json) chỉ áp dụng đúng cho `primary_source` (`83e7b991`, `AWSCognito` SHA-256 `d318cade...`). Không chuyển thẳng địa chỉ sang Nhóm A hoặc Nhóm B.

---

## 3. Tóm tắt các phát hiện đã xác minh (bằng chứng tĩnh & giải mã OLLVM/metadata)

### A. Ranh giới thành phần & SDK nhúng
- **`AWSCognito` (`83e7b991` / A) và `AWSS3` (B):** Đều chứa mã tùy chỉnh gộp chung giao diện menu (`TDMenuController` trong A/`83e7b991`, `ImGuiDrawView`/`MERMenuSettings85` trong B) với `APIServer` (`ASStatusView`, `ASRealtimeSocket`, `apiclient_*`, `RSA`, `FWEncryptorAES`).
- **Nhóm helper `1.336.176` byte (`Utilitypen`, `Runtime9r53i`, `Service1zyuy`, `Supportqvm`):** Là SDK kiểm tra/kết nối nhúng riêng, được `kgvn` và `UnityFramework` liên kết qua `LC_LOAD_DYLIB`. Cả 4 có `__TEXT.__text` trùng SHA-256 (`1.088.660` byte, prefix `13306670274d302c`), chứa 1 lớp ObjC (`_CAtxeUsERRVGcKyBtF` ở `Runtime9r53i`), vùng cấu hình XOR `0x7b` (`0x118fc0..0x1194a0`, 5 trường đã ẩn giá trị), dùng `kSecClassGenericPassword`, `_socket`/`_connect`, `_CCCrypt`/`_CCHmac`, `_dlopen`/`_dlsym` (`SystemVersion.plist`), **không** import `_exit` hay `NSUserDefaults`.
- **`UnityFramework` hook trampoline:** `83e7b991` (`dc96ca1a...`) thêm 2 segment tên Unicode `__＄\u200b` / `__＆\u200d` (`327.680` byte/segment) nhận `119` nhánh `B`/`BL` trực tiếp từ `__TEXT.__text`; Nhóm B (`cdc44f46...`) thêm `__HOOK_TEXT` / `__HOOK_DATA` (`131.072` byte/segment) với `7` nhánh trực tiếp từ `__TEXT.__text`.
- **`AoVCheat.zip` trong Nhóm B (`43d3c5e3...`):** Là snapshot lồng kiểm tra CRC đạt (`com.garena.game.kgvn`), tách biệt khỏi app ngoài (`com.tumadam.aovx`); chưa có bằng chứng app ngoài thực thi snapshot này.

### B. Luồng khởi động, khôi phục phiên và chẩn đoán `Network error` / `timeout` (`83e7b991`, `d318cade...`)
- **Khởi động & mở menu:** `__mod_init_func[13]` (`0x25233c4`) → `0x25233f8` (`dispatch_after` 3,0s `0xb2d05e00` ns) → `0x2523444` → `[MenuLoad checkAndExecutePaidBlock]` (`0x2523018`) → `_apiclient_set_token` (`0x9e61c0`) → `_apiclient_paid` (`0xa396f4`, block `0x2a29c20` → `MenuLoad.initTapGes` `0x2523084`).
- **Chuỗi mạng khởi động & khôi phục sau force-quit:**
  - `sub_a3e128` → `sub_cce678` → `sub_d3095c` → `sub_d328c0`: gọi `+[NetTool Post_AppendURL:myparameters:mysuccess:myfailure:]` (`0x1731260`, `timeoutInterval = 10.0` tại `0x17d32bc`), đường dẫn `/v4/client/package-v3` (`device_code`, `client_version` `"6.1.0"`, `timestamp`, `data`).
  - `sub_d463cc` parse JSON (`status`, `needUpdate`, `maintenance`, `requireAuth`, `clientIdMode`, ...) rồi gọi `sub_df243c` (đường dẫn `/v4/client/credential-v3`), hàm này gọi `sub_a61e84` (`VKKeychainIDFV`, `VKKeychainUDID`, `IDFA`, `standardUserDefaults` `integerForKey:`/`setInteger:forKey:`) và gửi `udid`, `package_token`, `device_code`, `device_name`, `device_version`, `client_version`, `timestamp`.
  - `sub_ecf864` đọc `code`, `time`, `data`, `key`, `expiredAt` để dựng giao diện `Hi %@` / `APIServer: %s` / `TAP_TO_CLOSE_DIALOG` khớp với ảnh chụp của người dùng — giải thích hợp lý vì sao đóng hẳn app rồi mở lại khi có mạng vẫn vào được mà không thấy đường ghi license key vào Keychain/`NSUserDefaults` ở `0x9e6000..0x10a7000`.
  - Form nhập key (`sub_f86e98` → `sub_fc05c4` → `sub_fcfa30` đường dẫn `/v4/client/key-v3` → `sub_ff8c10` / `sub_1059e9c`) kiểm tra các mã `LOGIN_KEY_DISABLED_ERROR`, `LOGIN_KEY_EXPIRED_ERROR`, `LOGIN_KEY_EXCEEDED_COUNT_ERROR`, `LOGIN_KEY_INVALID_ERROR`.
- **Chẩn đoán lỗi mạng & thoát app (`sub_e34c84` & `Language.loadLanguageData @ 0x22d47b4`):**
  - Cả hai callback `myfailure` khởi động (`0xe32cc8` và `0xfa202c`) đều gọi `sub_e34c84` (`0xe34c84..0xe4cb48`).
  - Nhánh `NSError.code == -1001` (`NSURLErrorTimedOut`, `0xe3d1b0: cmn x0, #0x3e9`) nạp tiêu đề `"Network error"` (`0x2a8e130`), nội dung `"Connect timeout"` (`0x2a8dff0`) và block `0x2a24af0` (`sub_1073a0c -> _exit`), gọi `0xe45398: bl #0x10689d8` (`setTapHandler:` + `showErrorWithTitle:message:`).
  - Nhánh `NSError.code == -1009` (`NSURLErrorNotConnectedToInternet`, `0xe3ea40: cmn x8, #0x3f1`) nạp `"Network error"` + dịch khóa `"NO_INTERNET_ERROR_MESSAGE"` (`"No internet connection"` / `"Không có kết nối mạng, vui lòng kiểm tra lại Wifi hoặc 4G"`), gắn block `0x2a24b10` (`sub_1073d88 -> _exit`) ở `0xe406a0`.
  - Các nhánh này cùng đi tới `0xe45810` (`dispatch_after` 2,0s `0x77359400` ns → `0x2a24b90 -> sub_1074920 -> _exit`). Tách riêng khỏi `ASStatusView.updateCountdownLabel` (`0x13eb654`: `"Auto close in %d seconds"`, tiếng Việt `"Ứng dụng sẽ đóng sau"`/`"giây"`) + `countdownTimerFired` (`0x13eb3b0 -> _exit(0)`).

### C. Định dạng tài nguyên & metadata
- **`game_resources.png` (`94.398.133` byte ở `83e7b991`):** Container 7z với `EncodedHeader` nén LZMA (`30.805 -> 343.903` byte); liệt kê được `3.208` tệp / `261` thư mục (`202.000.941` byte) ở `83e7b991` & A (`3.206` ở B). Stream thực dùng solid codec `0x22`, được `UnityFramework` (`0xcb94608`) đăng ký tên `OODLE` (`0xbd255f4`); `7z t` báo `Unsupported Method` mã thoát `2` trên Linux nên **chưa giải nén** nội dung.
- **`global-metadata.dat` (`af 1b b1 ea`, v29):** `UnityFramework` (`0xb00a6b8..0xb00ab28`) un-permute và giải XOR `+0x08..+0xc4` bằng base `0x00a8c72d`, khôi phục 29 bảng IL2CPP (`89` assembly từ `Project_d.dll`; `83e7b991` có 1 khoảng padding 4 byte `0x1744e7c..0x1744e80`, B liên tục hoàn toàn `0x100..41278340`). Đây là giải mã metadata, **không** phải khôi phục mã nguồn C#.
- **`gamelet2693aovdownloader_bin.zip`:** `.js` dùng header `PIX2CBJQ`, `.html` dùng header `10 00 00 00 PIX0`, còn `.png` là PNG chuẩn (`89 50 4e 47`).

---

## 4. Cách chạy kiểm kê chỉ đọc & kiểm tra tính toàn vẹn

1. **Kiểm tra hash toàn bộ các tệp skill so với manifest:**
   ```sh
   python3 -c '
   import json, hashlib, pathlib
   base = pathlib.Path("aov-ipa-menu-analysis")
   m = json.loads((base / "references/evidence-manifest.json").read_text())
   for rel, meta in m["files_except_this_manifest"].items():
       b = (base / rel).read_bytes()
       assert len(b) == meta["bytes"] and hashlib.sha256(b).hexdigest() == meta["sha256"], rel
   print("OK:", len(m["files_except_this_manifest"]), "files matched")
   '
   ```
2. **Kiểm kê một tệp IPA bằng script chỉ đọc (ví dụ đối chiếu `83e7b991`):**
   ```sh
   python3 aov-ipa-menu-analysis/scripts/inspect_ipa_menu.py \
     --ipa "/home/phuc/Bản tải về/83e7b991-1ee4-4da6-a42a-64ed61f3bed0.ipa" \
     --expect-binary-sha256 d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2 \
     --output /tmp/menu-inspection.json
   ```

---

## 5. Giới hạn chưa xác minh
1. Chưa có crash log / sysdiagnose hoặc packet capture trên thiết bị iOS để chứng minh 100% ca mất mạng thực tế đi qua nhánh `-1001` (`"Connect timeout"`) hay `-1009` (`"NO_INTERNET_ERROR_MESSAGE"`), cũng như nội dung JSON thực tế và khóa AES/RSA runtime.
2. Chưa có key chuỗi động truyền vào `integerForKey:`/`setInteger:forKey:` trong `sub_a61e84`.
3. Chưa giải nén được payload bên trong `game_resources.png` do thiếu bộ giải mã Oodle2 codec `0x22` trên Linux.
4. Chưa thực hiện kiểm thử runtime độc lập trên iPhone cho Nhóm A, Nhóm B, các hàm `UnityFramework` hook và từng mục chức năng trong menu.
