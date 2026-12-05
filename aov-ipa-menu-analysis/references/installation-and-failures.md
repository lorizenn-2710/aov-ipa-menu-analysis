# Chẩn đoán lỗi công cụ, cài IPA và khởi chạy

## Chọn đúng giai đoạn trước khi sửa

| Hiện tượng | Giai đoạn cần kiểm | Bằng chứng hữu ích | Hướng xử lý có căn cứ |
|---|---|---|---|
| ZIP/IPA không mở được hoặc thiếu app | Đóng gói | CRC, đường dẫn, Payload/app, plist/executable | Sửa công cụ đóng gói hoặc lấy lại nguồn đầy đủ; không vá logic menu |
| Installer từ chối chữ ký | Cài/xác minh | Log lỗi installer, page/special-slot hash, chữ ký nested | Ký lại bằng công cụ hỗ trợ định dạng hiện tại, framework trước/app sau; kiểm tiếp profile và quyền ký |
| Entitlement/profile không khớp | Cài/provisioning | Kiểm allowlist profile với entitlement trong chữ ký, bundle ID | Dùng profile/capability phù hợp; không sửa CMS hay xóa entitlement tùy tiện |
| Bản cập nhật bị từ chối do identity | Nâng cấp bản đã cài | App ID/prefix/team và lỗi upgrade thực tế | Xác định đúng danh tính trước; không tự gỡ app đang cài hoặc xóa dữ liệu |
| Cài được nhưng mở là thoát | Launch/runtime | Log dyld/CODESIGNING/crash có image UUID/slide | Phân biệt thư viện thiếu, chữ ký trang mã, ABI và lỗi bộ nhớ |
| Game chạy nhưng menu không hiện | Khởi tạo UI | Main thread, receiver/window/rootVC/scene, IPA/hash | Lần lại continuation và thời điểm UI; không kết luận timing từ timer tĩnh |
| Báo Network error/timeout rồi thoát | Logic mạng runtime | Mã lỗi/log đã che thông tin, trạng thái mạng thực tế | Đối chiếu luồng lỗi đúng binary; không gọi đây là lỗi cài đặt |

Không có một thông báo chung nào chứng minh duy nhất một nguyên nhân. `log_hints` chỉ phân nhóm mẫu chữ trong log, luôn giữ `root_cause_proven=false`.

## Audit chỉ đọc trên Linux

Từ thư mục skill, chọn output chưa tồn tại:

```sh
python3 scripts/validate_package.py
python3 scripts/audit_installation.py --ipa '/path/app.ipa' --output '/path/install-audit.json'
```

Có thể thêm `--app-root 'Payload/App.app'` khi nhiều app; `--ios-version '17.2'` chỉ khi đó là phiên bản đích thật. Để phân nhóm log có sẵn: thêm `--install-log '/path/log-da-che-thong-tin.txt'`. Công cụ không thu log từ thiết bị hoặc gửi log ra ngoài.

Audit trả JSON và exit 0 khi hoàn tất kiểm tra, **kể cả có findings lỗi**. Exit 2 là đầu vào/công cụ không xử lý được; không có report hoàn chỉnh. Kiểm `summary.static_errors`, `findings`, từng slice và `limitations`; không suy từ exit 0 hay 0 static errors rằng cài được.

Phạm vi đã làm:

- ZIP CRC, tên trùng/case/Unicode-normalization collision, kích thước và tỷ lệ nén.
- App plist/executable, MinimumOSVersion và platform/minimum OS trong build-version nếu có.
- Từng Mach-O/slice; vị trí và layout CodeDirectory; hash trang mã và special slots 1/2/3/5/7 cho vật liệu đã cung cấp.
- Profile CMS chỉ giải bọc payload có cấu trúc; thời hạn, số thiết bị/certificate và các kiểm entitlement chọn lọc. Không xuất UUID/UDID, tên profile, Team ID, certificate blob hay payload entitlement.
- Dependency từ load command; `@loader_path`, `@executable_path` và rpath riêng theo process app/appex và CPU/subtype. `candidate_present` không chứng minh dyld thực tế sẽ chọn file đó; weak/transitive/dlopen hoặc đường dẫn kế thừa phức tạp còn ngoài phạm vi.

## Đọc chữ ký đúng mức bằng chứng

`page_hash_status=matched` chỉ nói các trang trong code limit đang khớp một CodeDirectory. Nó không xác minh chữ ký CMS, certificate chain, thu hồi, quyền phân phối hoặc chính sách iOS. `unsigned_pre_signature_bytes>0` cảnh báo khoảng chưa được hash trước chữ ký; riêng khoảng đó chưa đủ kết luận chắc chắn chữ ký invalid. CodeDirectory rỗng, scatter hoặc layout chưa hỗ trợ giữ `unsupported`.

Ở bản primary đã sửa, thay đổi nằm ngoài vùng blob chữ ký. Chính blob/CodeDirectory và CodeResources có thể vẫn nguyên byte; lỗi nằm ở trang mã không còn khớp hash cũ trong CodeDirectory. Không mô tả nhầm thành “hash của chính CodeDirectory đã đổi”. Kiểm trực tiếp này phân biệt đúng vật liệu cần ký lại với tệp archive chỉ có CRC hợp lệ.

Special slot `mismatch` hoặc `missing` cho biết vật liệu đã seal không khớp/không còn trong phạm vi đã kiểm. `not_supplied` là chưa có dữ liệu ngoài binary để kiểm, không tự gọi là vật liệu bị mất. Audit kiểm hash file CodeResources ở slot 3, **chưa** xác minh toàn bộ `files2`, nested requirement hay resource seal bên trong nó.

XML entitlement blob và DER entitlement blob là hai dữ liệu riêng. Công cụ đọc chọn lọc plist XML nhưng chưa giải DER; khi chỉ có DER, không gọi đó là “không có entitlement”. Với legacy XML đã seal mà thiếu DER, báo cần kiểm công cụ ký/định dạng mới, không tự tổng hợp DER hoặc bỏ capability. Apple mô tả các slot và yêu cầu này trong [TN3126](https://developer.apple.com/documentation/technotes/tn3126-inside-code-signing-hashes).

Profile là allowlist, không phải mọi capability trong nó đều bắt buộc có trong chữ ký. Chỉ kiểm application identifier, team identifier, keychain groups và get-task-allow theo phạm vi module; entitlement khác và DER còn chưa kiểm. CMS payload chưa được xác minh nên các mismatch chỉ là bằng chứng cần đối chiếu, không chứng minh profile tin cậy. Apple phân biệt danh tính ký, app, thiết bị, thời hạn và entitlement trong [TN3125](https://developer.apple.com/documentation/technotes/tn3125-inside-code-signing-provisioning-profiles).

Trong fat executable, giữ entitlement checks theo từng slice và báo conflict; không lấy slice cuối đại diện. Mỗi extension có executable root và profile riêng; không mượn rpath/entitlement/profile của app host để kết luận.

## Những kiểm chứng vẫn cần macOS/thiết bị

Nếu có macOS, có thể kiểm một bundle đã giải nén bằng công cụ chính thức:

```sh
codesign --verify --deep --strict --verbose=4 '/path/Payload/App.app'
```

Đây vẫn không thay thế thử cài đúng profile/chứng chỉ/thiết bị. Không gọi các parser Linux là thay thế đầy đủ `codesign` hoặc kiểm tra iOS. Nguồn chính thức: [TN2318](https://developer.apple.com/library/archive/technotes/tn2318/), [TN2319](https://developer.apple.com/library/archive/technotes/tn2319/), [chẩn đoán entitlement](https://developer.apple.com/documentation/bundleresources/diagnosing-issues-with-entitlements).

Khi có lỗi thực tế, cần tối thiểu: hash IPA trước/sau ký nếu có, model/iOS do người dùng cung cấp, cách ký/cài và nguyên văn mã lỗi hoặc đoạn log liên quan đã che dữ liệu. Lỗi device membership/trust/certificate revocation cần kiểm trên đúng kênh ký và thiết bị; công cụ hiện tại chỉ đếm danh sách thiết bị, không thu UDID hoặc xác nhận thiết bị có được cấp quyền.

Không tự đổi Bundle ID/Team, gỡ bản đang cài, thay tài khoản, lấy khóa ký hoặc bật/tắt bảo vệ hệ thống để “thử xem”. Đưa quyết định sửa vào đúng nguyên nhân và phạm vi người dùng đã yêu cầu; bảo toàn dữ liệu và nguồn.

## Các lỗi code đã tái hiện và sửa ở bản 4

| Lỗi được tái hiện | Hậu quả trước sửa | Sửa và kiểm chứng |
|---|---|---|
| Metadata đọc dở bị normalized thành danh sách rỗng | Báo khớp metadata giữa code khác nhau | Chỉ băm/so metadata đầy đủ; kiểm cả report schema 1 cũ |
| `__text` kích thước 0 | Hash rỗng bị coi là code giống nhau | Loại khỏi bằng chứng mã |
| Deflate hỏng/compression chưa hỗ trợ | Traceback thay vì lỗi JSON | Bắt lỗi thư viện nén, exit 2 và không tạo output |
| Symlink thư mục không liệt kê trong gói | Validator vẫn báo valid | Kiểm mọi symlink trong inventory |
| Ghi report sau khi xuất IPA final | Disk-full có thể để IPA final thiếu report | Ghi/đóng cả IPA.partial và JSON.partial trước khi promote |
| Rpath dùng nhầm kiến trúc hoặc app host | Báo tìm được/thiếu thư viện sai | Map process root + CPU/subtype, kiểm extension riêng |
| Entitlement bị ghi đè bởi slice cuối | Bỏ mất mismatch | Lưu và so từng slice, báo conflict đã che dữ liệu |
| Có hash slot nhưng payload không có | Không có finding rõ | Phân biệt known missing và not supplied |

Hai lần rename IPA/report là hai thao tác, chưa phải transaction. Nếu rename thứ hai lỗi, IPA final có thể đã tồn tại nhưng JSON hoàn chỉnh còn ở `patch-verification.json.partial`; công cụ không báo thành công. Kiểm hash và report trước khi phục hồi tên, không ghi đè nguồn hoặc tự xóa thư mục có dữ liệu khác.

Chạy toàn bộ regression mà không cần iPhone:

```sh
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

Kiểm thực tế nguồn/bản thử trước ký và kết quả test nằm trong [installation-evidence.json](installation-evidence.json). Đợt này không sửa IPA đã giao, không ký, không cài thử hoặc kết luận thêm về runtime iOS. Nguồn Apple được đối chiếu ngày 2026-11-30; định dạng nội bộ có thể đổi, nên giữ trạng thái chưa hỗ trợ khi gặp layout mới.
