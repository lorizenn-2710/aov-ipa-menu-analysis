# Nghiên cứu IPA Aov/TUMADAM và xây menu iOS — bản 8

Thư mục này tập hợp **skill nghiên cứu menu IPA**, **manifest bằng chứng**, công cụ xuất cấu trúc menu và **mã UIKit nguyên gốc để tạo menu tùy chỉnh**. Quy trình tái tạo primary lịch sử được giữ riêng theo đúng hash. Gói skill trong `aov-ipa-menu-analysis/` không chứa IPA, token hay thông tin ký riêng tư. Bản IPA tạo riêng nằm ngoài gói skill trong `artifacts/builds/`; không tự upload hoặc cài lại skill toàn máy. Xem mục 12 cho bộ chức năng tùy chỉnh, giao diện nghiên cứu và IPA thử bản 8.

---

## 1. Cấu trúc thư mục

```text
/home/phuc/Bản tải về/ipa_crack/
├── README.md                                        # Tệp tổng hợp & điều hướng này
├── tools/rebuild_primary_startup.py                  # Entry point tương thích, gọi script trong skill
├── artifacts/                                       # Báo cáo, IPA riêng và ZIP chia sẻ được sinh ra
└── aov-ipa-menu-analysis/                           # Gói skill; ZIP chia sẻ loại cache và binary
    ├── SKILL.md                                     # Quy trình, phân loại bằng chứng và kết quả cập nhật mới nhất
    ├── README-vi.txt                                # Hướng dẫn dùng skill (Codex / AI khác)
    ├── scripts/
    │   ├── inspect_ipa_menu.py                      # Kiểm kê Mach-O/menu chỉ đọc
    │   ├── analyze_variants.py                      # Quét mọi Mach-O, phân loại/so sánh biến thể
    │   ├── audit_installation.py                    # Kiểm gói/hash chữ ký/profile, không ký hoặc cài
    │   ├── review_case.py                           # Tổng hợp yêu cầu/bằng chứng, chỉ đọc IPA
    │   ├── report_io.py                             # Publish JSON hoàn chỉnh, không ghi đè
    │   ├── signature_checks.py                      # Backend kiểm trang mã/special slot
    │   ├── profile_checks.py                        # Backend đọc CMS/profile, output đã che thông tin
    │   ├── test_variant_analysis.py                 # Hồi quy bằng fixture tổng hợp
    │   ├── rebuild_primary_startup.py               # Tái tạo đúng mẫu primary, xuất IPA riêng
    │   └── validate_package.py                      # Kiểm inventory/SHA-256 gói skill
    └── references/
        ├── evidence-manifest.json                   # Manifest hash, địa chỉ VM, bằng chứng lỗi/tài nguyên/helper
        ├── menu-guide-vi.md                         # Tổng quan 5 tab menu của mẫu lịch sử (MAIN, AIMBOT, MODSKIN, AUTO, MACRO)
        ├── menu-catalog.json                        # Danh mục nhãn/trang menu của primary_source
        ├── menu-structure.json                      # Cấu trúc lớp/selector/handler menu
        ├── menu-state.json                          # Khóa cấu hình & đường đọc/ghi trạng thái menu
        ├── startup-and-testing.md                   # Luồng UI, tái tạo, ký lại và giới hạn thử
        ├── primary-rebuild-evidence.json            # Bằng chứng build và phản hồi iPhone mới
        ├── reuse-prompt-vi.txt                      # Prompt đầy đủ và bản ngắn dùng lại
        ├── variant-analysis.md                     # Quy trình tiếp nhận nhiều họ IPA
        ├── variant-research.json                   # Bằng chứng nghiên cứu primary/A/B
        ├── installation-and-failures.md             # Phân biệt lỗi đóng gói/cài/launch/runtime
        ├── installation-evidence.json              # Audit thật và regression bản 4
        ├── workflow-and-acceptance.md               # Chọn mode, chia yêu cầu và đóng acceptance
        ├── workflow-evaluations.json               # Ca đánh giá hành vi và trạng thái đã chạy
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

## 6. Bản primary đã tái tạo và prompt dùng lại

- Đã tái tạo đúng SHA-256 cả IPA thử `b0387a7a…` và binary `e135d075…`; thay một lệnh tại `0x2523038`, chỉ member AWSCognito đổi nội dung. Nguồn gốc được giữ nguyên.
- Sau khi nhận IPA, người dùng báo cài trên iPhone và dùng ổn (`user_report`). Chưa có hash sau ký lại, iOS/model cho lần thử mới hoặc kiểm thử độc lập từng chức năng. Không dùng xác nhận này cho A/B.
- Đã sửa trạng thái tóm tắt metadata B trong manifest để khớp bằng chứng giải mã header/bảng; không nâng thành khôi phục mã nguồn C#.
- Đọc [hướng dẫn tái tạo](aov-ipa-menu-analysis/references/startup-and-testing.md) và [prompt dùng lại](aov-ipa-menu-analysis/references/reuse-prompt-vi.txt). Script `tools/rebuild_primary_startup.py` ở ngoài gói chỉ là entrypoint tương thích, gọi script chính trong skill.

Đường dẫn prompt có thể sao chép:

```text
/home/phuc/Bản tải về/ipa_crack/aov-ipa-menu-analysis/references/reuse-prompt-vi.txt
```

Kiểm gói bằng `python3 aov-ipa-menu-analysis/scripts/validate_package.py`. Script chỉ đọc, kiểm danh sách tệp, byte và SHA-256; thư viện chuẩn Python 3.11+ là đủ.

## 7. Khảo sát đa biến thể — bản 3

`analyze_variants.py` quét theo magic, không phụ thuộc tên framework; giữ từng slice unsupported, đối chiếu hash binary/section và lớp/selector. Đã quét 26/26/28 Mach-O trên primary/A/B và nhận đúng AWSCognito/AWSCognito/AWSS3 làm component cần phân tích menu. Không coi các kết quả này là bản sửa A/B hay công cụ bypass phổ quát.

Đọc [quy trình đa biến thể](aov-ipa-menu-analysis/references/variant-analysis.md). Ví dụ từ thư mục gốc dự án, dùng tên output chưa tồn tại:

```sh
python3 aov-ipa-menu-analysis/scripts/analyze_variants.py --ipa '/path/reference.ipa' --output artifacts/reports/reference-discovery.json
python3 aov-ipa-menu-analysis/scripts/analyze_variants.py --ipa '/path/new.ipa' --compare artifacts/reports/reference-discovery.json --output artifacts/reports/new-discovery.json
python3 aov-ipa-menu-analysis/scripts/test_variant_analysis.py -v
```

Bản 3 giữ script tái tạo primary và IPA đã thử trước đó; đợt nâng cấp này không sửa IPA khác hoặc chạy thử iOS mới. Các URL nguồn Apple/dyld/objc4 và giới hạn định dạng mới nằm trong tài liệu đa biến thể.

## 8. Chẩn đoán lỗi code và cài đặt — bản 4

Đã bổ sung audit chỉ đọc, kiểm hash trang mã/special slot và profile/entitlement đã che thông tin; kiểm dependency theo từng process app/extension và kiến trúc. Đã sửa các lỗi so khớp metadata chưa đủ, section mã rỗng, lỗi nén gây traceback, symlink inventory và thứ tự xuất IPA/report. Bộ regression gồm 49 tests.

```sh
python3 aov-ipa-menu-analysis/scripts/audit_installation.py --ipa '/path/app.ipa' --output artifacts/reports/install-audit.json
python3 -m unittest discover -s aov-ipa-menu-analysis/scripts -p 'test_*.py' -v
```

Trên IPA gốc/bản thử trước ký: audit đều đọc 26 component; bản thử phát hiện trang mã AWSCognito không khớp chữ ký cũ, cần ký lại. Đây không phải kiểm chữ ký CMS/trust hoặc xác nhận bản đã ký trên iPhone. Xem [hướng dẫn và giới hạn](aov-ipa-menu-analysis/references/installation-and-failures.md). Bản 4 không sửa IPA đã giao hoặc thực hiện cài thử mới.

## 9. Bóc tách yêu cầu và bằng chứng — bản 5

Yêu cầu hiện tại quyết định mode research/diagnose/rebuild/skill_update. Bản 5 có acceptance matrix, issue register và decision record ngắn; không biến giao artifact thành xác minh hành vi. Kết quả và quyền trong tài liệu lịch sử đã được gắn scope, không là quyền hoặc kết quả cho phiên/mẫu mới.

`review_case.py` tổng hợp discovery/audit chỉ đọc, đối chiếu hash và app-root, kiểm nguồn không đổi trong quá trình chạy. `prepare_rebuild` chỉ kiểm đầu vào, không tạo IPA. Báo cáo JSON được staging/publish độc quyền; lỗi ghi không để report cuối dở dang. Các lỗi legacy minimum OS, platform macOS, signed app-id so với bundle và selector chưa đọc đủ đã có test và bản sửa.

```sh
python3 aov-ipa-menu-analysis/scripts/review_case.py --ipa '/path/app.ipa' --mode research --output artifacts/reports/case-review.json
```

Đọc [workflow và acceptance](aov-ipa-menu-analysis/references/workflow-and-acceptance.md). `package-validation.json` schema 2 phân biệt lần kiểm hiện tại với snapshot lịch sử; validator integrity không tự chạy lại các assertion trong đó.


---

## 10. Nghiên cứu lõi menu và menu UIKit tùy chỉnh — bản 6

Bản 6 kiểm lại bốn đường dẫn đầu vào (ba SHA-256 khác nhau), đọc sâu code UI,
state, picker/cache/provider và bổ sung công cụ xuất cấu trúc dùng cho IPA mới.
Nghiên cứu mới đọc 90 method ObjC và hai helper; renderer lớn của B có một
cửa sổ quét bị cắt, không tuyên bố đã khôi phục toàn bộ logic game/source.

- [Nghiên cứu code mới](aov-ipa-menu-analysis/references/menu-core-research-v6.md):
  containment/lifecycle, khác biệt state A/primary, helper slider, catalog/cache,
  pipeline Metal và phần unresolved, có địa chỉ và hash từng nguồn.
- [Tái dựng và tích hợp](aov-ipa-menu-analysis/references/menu-reconstruction-and-integration.md):
  phân biệt xuất cấu trúc, copy binary, dựng UI mới, adapter và code được load.
- [Exporter](aov-ipa-menu-analysis/references/menu-model-extraction.md): class,
  selector/type, property, ivar/category giải được, code fingerprints và ứng viên
  nhánh trực tiếp; không xuất source hay thân mã máy.
- [NativeMenuKit](aov-ipa-menu-analysis/references/native-menu-kit.md): source
  UIKit nguyên gốc, bubble/panel, tab/scroll, toggle/slider/choice/action,
  namespace preferences và callback cho app. Cho phép 1–8 tab, không khóa theo Aov.
- [Kiểm chứng v6](aov-ipa-menu-analysis/references/menu-v6-validation.json):
  phân biệt kiểm thực tế lần này với lịch sử, native compile/runtime chưa chạy.

Ví dụ từ thư mục gốc dự án, dùng đường dẫn đầu ra mới:

```sh
python3 -B aov-ipa-menu-analysis/scripts/analyze_variants.py --ipa '/path/new.ipa' --output '/path/discovery.json'
python3 -B aov-ipa-menu-analysis/scripts/export_menu_model.py --ipa '/path/new.ipa' --member 'Payload/Example.app/Frameworks/Example.framework/Example' --class-prefix 'MyMenu' --output '/path/menu-model.json'
python3 -B aov-ipa-menu-analysis/scripts/prepare_native_menu.py --config 'aov-ipa-menu-analysis/assets/NativeMenuKit/menu.example.json' --check-only
python3 -B aov-ipa-menu-analysis/scripts/prepare_native_menu.py --config '/path/custom-menu.json' --target-ipa '/path/new.ipa' --output-dir '/path/new-menu-sources'
```

Preparer tạo source/config và assessment, không sửa IPA. Tích hợp được hỗ trợ
bằng source host: compile/link, host gọi install, nối feature adapter, rồi
archive/sign bằng Xcode. Máy Ubuntu hiện không có Xcode/iOS SDK; chưa compile
Objective-C, chạy sáu XCTest native hoặc cài menu mới lên iPhone. Đây không phải
injector tự động hoặc bằng chứng chức năng gameplay được khôi phục. Kit yêu cầu
iOS 13+, trong khi các IPA mẫu khai báo minimum 10.0; cần quyết định deployment
ở source build, không chỉ sửa plist.

Gói v6 giữ dữ liệu v5 trong `references/historical-case-notes-v5.md`; SKILL.md
hiện chuyển sang workflow tổng quát, đọc tài liệu chuyên biệt khi cần. Không
thay đổi các IPA đầu vào hoặc bản primary lịch sử đã giao.


## 11. Build native và thêm module vào IPA thực tế — bản 7

Đã build/link framework ARM64 iOS 13 thực sự trên Ubuntu bằng clang/Darwin
linker và iPhoneOS16.5 SDK. Không còn chỉ là source scaffold. Toolchain/SDK nằm
riêng trong `artifacts/toolchains/`, không đưa vào gói skill hoặc sửa toolchain toàn máy.

Module mới dùng UIKit công khai, có bubble/panel, hai tab và bốn control có adapter
thật: appearance, hiện lưới, độ trong lưới, thông tin module. Tự gắn UI qua lifecycle
notifications với retry hữu hạn; hỗ trợ cả scene và legacy. Cả ba IPA mẫu không
khai báo SceneManifest nên fallback legacy là điều kiện thực tế, không chỉ thêm ví dụ.

Đã tạo IPA riêng cho primary/A/B. Chỉ main header, app minimum OS khi cần và các
file framework mới thay đổi; mã game, xác thực và các framework cũ giữ hash. Binary
module public API được link thêm vào hai app thử sạch legacy/scene. App thử giúp
phân biệt lỗi module/UI với logic của game gốc, không chứa binary game.

| Artifact | Đường dẫn tương đối từ gốc dự án |
|---|---|
| Primary final | `artifacts/builds/primary-native-menu-v7-final/NativeMenuKit-embedded-resign-required.ipa` |
| A | `artifacts/builds/A-native-menu-v7/NativeMenuKit-embedded-resign-required.ipa` |
| B | `artifacts/builds/B-native-menu-v7/NativeMenuKit-embedded-resign-required.ipa` |
| App thử legacy | `artifacts/builds/native-menu-v7-demo/NativeMenuDemoLegacy.ipa` |
| App thử scene | `artifacts/builds/native-menu-v7-demo/NativeMenuDemoScene.ipa` |

Các artifact xuất ra là bản **trước ký**. Người dùng sau đó báo ký/cài demo bằng ESign và xác nhận nút menu, mở panel, lưới và độ trong hoạt động (`user_report`); chưa có hash sau ký hay thử iPhone độc lập. Người dùng cũng báo bản primary v7 chạy cùng menu, nhưng vẫn yêu cầu UID/key gốc; đây là user_report, chưa kiểm độc lập từng tính năng. Bản prototype `primary-native-menu-v7/`
dùng module ẩn public exports đã được thay bằng thư mục `...-final/`; prototype
không phải artifact giao để kiểm. Restore và các tương tác chưa được báo chi tiết vẫn cần kiểm trên thiết bị sau ký. Mã xác thực gốc không bị thay; module
không khôi phục các tính năng gameplay chỉ từ tên menu.

Công cụ và hướng dẫn:

- [Build framework](aov-ipa-menu-analysis/scripts/build_native_menu.py), [autoload](aov-ipa-menu-analysis/references/native-menu-autoload.md).
- [Embedder](aov-ipa-menu-analysis/scripts/embed_native_menu.py), [giới hạn tích hợp binary](aov-ipa-menu-analysis/references/binary-menu-integration.md).
- [Demo builder](aov-ipa-menu-analysis/scripts/build_menu_demo.py), [hướng dẫn thử](aov-ipa-menu-analysis/references/native-menu-demo.md).
- [Core state/consumer mới](aov-ipa-menu-analysis/references/menu-state-consumers-v7.md): getter/setter, migration, clamp, UI consumer và điều chưa giải.
- [Kiểm chứng v7](aov-ipa-menu-analysis/references/menu-v7-validation.json) giữ hash artifact, test và phần runtime chưa xác minh.

Embedder áp dụng được cho nguồn khác nếu **chính nguồn đó** vượt kiểm định dạng,
CPU/subtype/platform, cryptid và zero-padding; không khóa vào ba SHA mẫu. Nguồn pin
là tham số của lần chạy, không tự sửa hoặc bỏ qua kiểm khi gặp binary khác cấu trúc.

```sh
python3 -B aov-ipa-menu-analysis/scripts/build_native_menu.py --clang '/path/clang' --sdk '/path/iPhoneOS.sdk' --config 'aov-ipa-menu-analysis/assets/NativeMenuKit/menu.embedded-example.json' --output-dir '/path/new-framework-build'
python3 -B aov-ipa-menu-analysis/scripts/embed_native_menu.py --ipa '/path/input.ipa' --expected-source-sha256 'HASH_64_HEX' --framework-dir '/path/new-framework-build/NativeMenuKit.framework' --output-dir '/path/new-ipa-build'
python3 -B aov-ipa-menu-analysis/scripts/build_menu_demo.py --clang '/path/clang' --sdk '/path/iPhoneOS.sdk' --framework-dir '/path/new-framework-build/NativeMenuKit.framework' --output-dir '/path/new-demo-build'
```

Đã phát hiện và kiểm âm lỗi public visibility: module prototype tự khởi tạo được
về cấu trúc nhưng không export class để host link. Bản final bỏ cờ ẩn exports; hai
demo dùng public class thật link thành công, còn module cũ bị linker từ chối.
Không coi compile riêng từng `.m` là đã kiểm hợp đồng giữa app và framework.


## 12. Menu có chức năng tùy chỉnh và nghiên cứu giao diện gốc — bản 8

Đã có bộ menu với 12 handler hiển thị thực: lưới (bật/tắt, độ trong, khoảng cách),
chủ đề, ghi chú (nội dung, bật/tắt, cỡ chữ, màu), bộ đếm (tăng, reset, bật/tắt)
và thông tin module. Renderer nhận năm kiểu control, có text, picker tìm kiếm,
sidebar, panel kéo được và appearance cấu hình bằng JSON.

Muốn thêm tính năng, viết factory native riêng, khai báo ID/type trong manifest
và thêm control vào JSON. Build nhận `--features-source` và `--features-manifest`;
loader generic giữ nguyên. Bộ custom mẫu có bốn ID riêng để minh họa đường này.
JSON cấu hình giao diện; tác dụng thật do handler gọi API/code của app thực hiện.

| Bản để thử bằng ESign | Đường dẫn từ gốc dự án |
|---|---|
| 12 chức năng mẫu, ưu tiên thử trước | `artifacts/builds/native-menu-v8-demo-functional-final/MenuV8FuncLegacy.ipa` |
| Bộ chức năng custom riêng | `artifacts/builds/native-menu-v8-demo-custom-final/MenuV8CustomLegacy.ipa` |
| Giao diện nghiên cứu theo catalog gốc | `artifacts/builds/native-menu-v8-demo-original_ui-final/MenuV8StudyLegacy.ipa` |

Mỗi thư mục còn có bản Scene với identity riêng. Đây là app demo do dự án tạo,
không chứa binary game, trước ký. Các build/ZIP/source contract đã kiểm trên Ubuntu;
v8 chưa được chạy trên iPhone. Phản hồi v7 được giữ riêng và không xác nhận v8.

Nhánh nghiên cứu có 24 khoảng method UI với 15.722 instruction ARM64 ở hai mẫu,
106 record đối số API UI và pseudocode geometry diễn giải bằng tay. Đã xuất listing
dễ đọc vào `artifacts/generated/original-ui-study-v8/disassembly/`.
`source-component.bin` cùng thư mục cha là bản copy nguyên AWSCognito để đọc local,
không phải menu đã tách độc lập hoặc source Objective-C đã khôi phục.

Preset `primary-study` dùng công thức layout và palette đã xác định, nhưng font,
hit target và widget của renderer mới có khác biệt. Chưa chứng minh giống từng pixel;
28 control study chưa có handler được disable. Chưa phục hồi toàn bộ logic game.

Đọc [hướng dẫn tùy chỉnh](aov-ipa-menu-analysis/references/menu-customization-v8.md),
[registry](aov-ipa-menu-analysis/references/native-menu-features-v8.md),
[renderer](aov-ipa-menu-analysis/references/native-menu-renderer-v8.md),
[layout gốc](aov-ipa-menu-analysis/references/original-menu-layout-v8.md) và
[kiểm chứng v8](aov-ipa-menu-analysis/references/menu-v8-validation.json).

Mã chỉnh sửa trực tiếp nằm trong `aov-ipa-menu-analysis/assets/NativeMenuKit/`:
`NMKMenuController.m` (giao diện), `NMKDemoFeatures.m` (12 handler),
`NMKCustomFeatures.example.m` (factory riêng), cùng JSON menu/manifest tương ứng.


Bản primary gắn module functional v8 nằm tại
`artifacts/builds/primary-native-menu-v8-functional/NativeMenuKit-embedded-resign-required.ipa`.
Embedder đã kiểm CRC và hash toàn bộ member: giữ nguyên các framework game/auth cũ,
chỉ thêm module, dependency ở header và nâng minimum OS lên 13 khi cần. Cần ký lại
bằng ESign; bản này vẫn dùng xác thực và chức năng gốc của ứng dụng.


Thư mục giao file ngắn: `/home/phuc/Bản tải về/ipa_crack/Menu-v8/`.
Có `01-Menu-chuc-nang.ipa`, `02-Menu-custom.ipa`, `03-Menu-giao-dien-nghien-cuu.ipa`,
`HUONG-DAN.txt` và ZIP skill v8. Cả 168 regression Python, custom factory forward-test
và 121 kiểm tra artifact độc lập đều đạt; không thay thế kiểm thử UI trên iPhone.


## Menu tự viết theo phong cách tương tự

Bản mới dùng preset tối với sidebar 5 tab tiếng Việt và 12 handler hiển thị đã viết
và build. Không có mục game chưa triển khai trong cấu hình này.
File để ký ESign: `/home/phuc/Bản tải về/ipa_crack/Menu-tu-viet/Menu-tu-viet.ipa`.
Mã nguồn và cấu hình: `Menu-tu-viet/Menu-tu-viet-ma-nguon.zip`.
Có thêm bản Scene để kiểm lifecycle. Chưa kiểm UI trên iPhone, chưa cam kết giống từng pixel.
Native source v8 không đổi; lần này chỉ tạo config tiếng Việt, build framework/2demo
và bộ giao file riêng, giữ nguyên release v8.
