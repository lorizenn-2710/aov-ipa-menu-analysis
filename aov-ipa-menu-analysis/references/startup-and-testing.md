# Khởi động, tái tạo và kết quả kiểm thử

## Cập nhật tái tạo primary và phản hồi iPhone

Chỉ dùng các địa chỉ dưới đây cho primary `83e7b991-1ee4-4da6-a42a-64ed61f3bed0.ipa`, không chuyển sang nhóm A/B. [primary-rebuild-evidence.json](primary-rebuild-evidence.json) lưu đối chiếu từng member, phân tích lệnh và báo cáo người dùng; manifest kiểm hash tài liệu đó.

| Đối tượng | SHA-256 |
|---|---|
| IPA gốc | `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac` |
| AWSCognito gốc, arm64 | `d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2` |
| IPA thử trước ký lại | `b0387a7a942e9c970aeb7717c65fc7eaf252d02fdbdce3cbb0fded7ac08bf6bb` |
| AWSCognito thử trước ký lại | `e135d0750e83442a0c4248935c24dfa78a7d94c2741399c7ab30406e5538c851` |

App khai báo bundle ID `com.tumadam.aovx`, phiên bản `5.4`, build `1.64.1.1789525`. Hash trước ký lại không phải hash đã đo từ bản cài iPhone; ký lại hoặc đổi metadata có thể đổi hash.

### Đường khởi tạo và thay đổi đã tái tạo

```text
0x2523444: tạo/lưu MenuLoad vào BSS 0x2b8da38
  → checkAndExecutePaidBlock (0x2523018)
  → apiclient_set_token (0x9e61c0), giữ nguyên ở bản thử
  → gốc: tail B apiclient_paid (0xa396f4), truyền block 0x2a29c20
  → block invoke 0x252303c
  → dispatch_async(main queue, block 0x2a29c40)
  → block invoke 0x2523070, đọc receiver từ BSS
  → MenuLoad.initTapGes (0x2523084)
  → TDMenuController.shared.installInWindow: (0x241d54c)
```

| Member | VM chưa cộng ASLR | File offset | Lệnh gốc | Lệnh thử |
|---|---|---|---|---|
| `Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito` | `0x2523038` | `0x2523038` | `af599417`, `b #0xa396f4` | `01000014`, `b #0x252303c` |

Hai địa chỉ bằng nhau trong binary cụ thể này; script vẫn đổi VM qua segment. Bản thử đi vào continuation sẵn có sau khi giữ lời gọi cấu hình trước đó. Không xóa SDK, hook game hoặc sửa các kết nối độc lập khác.

Review ABI tĩnh: caller khôi phục `x29/x30` và SP 16 byte trước `B`; `B` giữ LR. Continuation cấp 32 byte stack, lưu/khôi phục `x19/x20` và `x29/x30`, khôi phục SP trước tail-call `dispatch_async`, giữ alignment 16 byte. Nó đặt lại `x0` thành main queue, `x1` thành global block thứ hai; receiver được invoke thứ hai lấy từ BSS đã gán trước đó.

Hai block dùng descriptor `0x2a24e98`, size 32, signature `v8@?0`; không có phần capture vượt header. GOT `0x2a24250` được đối chiếu thành `__dispatch_main_q`; stub `0x2539324` là `_dispatch_async`. Không có capture không chứng minh độc lập mọi trạng thái heap/global. Đây là kiểm mã lệnh tĩnh, không phải mô phỏng CPU/iOS.

### Tái tạo khi người dùng yêu cầu sửa đúng mẫu

Khi quyền sửa đã được xác nhận cho mục tiêu hiện tại, dùng script trong gói:

```sh
python3 scripts/validate_package.py
python3 scripts/rebuild_primary_startup.py \
  --ipa '/đường/dẫn/tới/83e7b991-1ee4-4da6-a42a-64ed61f3bed0.ipa' \
  --output-dir '/đường/dẫn/tới/thư-mục-kết-quả-mới'
```

Các script cần Python 3.11+ và thư viện chuẩn. Thư mục đầu ra phải chưa tồn tại. Inspector và validator chỉ đọc; rebuilder tạo IPA riêng, không chạy app, gọi máy chủ, ký hoặc upload. Báo cáo được xuất thành `patch-verification.json`.

Script kiểm hash toàn IPA/binary, arm64, ánh xạ offset, opcode và đích nhánh; bắt buộc binary kết quả trùng hash thử lịch sử. Nó kiểm CRC, đường dẫn trùng, danh sách/thứ tự/metadata đã chọn và SHA-256 mọi member; chỉ AWSCognito được đổi. Hash IPA gốc được kiểm lại sau build. Nguồn sai hash và đầu ra có sẵn bị từ chối.

Việc trùng hash toàn IPA là kết quả trên môi trường đã kiểm, không phải điều kiện mà script ép đạt bằng mọi cách. Nếu môi trường đóng ZIP tạo byte nén khác nhưng binary và nội dung từng member vẫn đúng, ghi hash IPA mới cùng kết quả `matches_historical_test_ipa`; không thay hash lịch sử hoặc tuyên bố hai IPA trùng byte.

Nếu nguồn đã ký lại/đổi metadata, không tắt kiểm hash để ép script chạy: xác định lại nguồn và binary trước. Với A/B hoặc hash binary mới, tìm lại lớp/selector/callback và mọi địa chỉ nếu được yêu cầu phân tích/sửa mẫu đó. Giữ bằng chứng primary, không thay nó bằng mẫu mới.

### Bằng chứng và giới hạn lần thử mới

- `code_reference`: CRC ZIP qua, 606 mục; SHA-256 từng member xác nhận chỉ AWSCognito đổi. Metadata Mach-O/menu không đổi ngoài lệnh đã nêu.
- `metadata/hash`: Cả IPA và binary đầu ra trùng SHA-256 bản thử lịch sử.
- `user_report`: Sau khi nhận bản dựng, người dùng nói: “tôi vừa thử cài trên iphone được dùng ổn có thể dùng”. Ghi nhận cài được và dùng được theo người dùng; không suy thành mọi chức năng đã qua thử nghiệm.
- `unknown`: Chưa có hash sau ký lại, model/iOS cho lần thử này, cách ký, log, số lần lặp hoặc bảng từng chức năng. Không gán model/iOS từ ảnh cũ cho lần thử mới.
- `unknown`: Nhóm phân tích chưa tự thực thi trên iOS. Giữ `ios_runtime_tested_independently: false`.

`initTapGes` chọn `UIApplication.windows`, fallback `firstObject`; `installInWindow:` trả về nếu window/root controller nil. Không thấy retry rõ trong hai thân phương thức, chưa chứng minh cả chương trình không có retry. Giữ delay lịch sử; đường mới có thể đến UI sớm hơn nhập key. Timing/scene vẫn cần quan sát thiết bị.

Cần ký lại framework rồi app chứa nó bằng công cụ/chứng chỉ/provisioning/entitlement phù hợp. Không yêu cầu khóa riêng. Đổi Bundle ID để cài song song là thay đổi riêng có thể ảnh hưởng đăng nhập/Keychain/dịch vụ.

Nếu điều tra lỗi, ghi IPA/hash trước và sau ký (nếu có), model/iOS được cung cấp, main thread, receiver/window/rootVC và kết quả gắn UI. Thử ít nhất ba lần mở lạnh và ba lần từ nền trước khi báo độ ổn định lặp lại; kiểm riêng đăng nhập, kết nối và các chức năng cần giữ. Các ca key hợp lệ/hết hạn/thu hồi ở mục chẩn đoán phiên áp dụng cho bản gốc hoặc luồng phiên còn được dùng, không tự coi là phép thử cần chạy lại cho bản startup này.

Đầu ra gồm IPA riêng, bảng byte/địa chỉ/hash, kiểm chứng và phần chưa thử. Luôn đưa đường dẫn tuyệt đối trong khối văn bản vì người dùng không mở được liên kết Markdown. Chỉ nói có link công khai khi thực sự đã tạo và kiểm link; không tự upload.

## Ghi chép lịch sử giữ để đối chiếu

Các mục bên dưới là nội dung trước lần tái tạo này. Mô tả tải lại qua trang chia sẻ là ghi chép lịch sử, chưa được tái kiểm trong phiên mới và không chứng minh một link hiện còn truy cập được.

## Mẫu được nghiên cứu

IPA gốc: `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac`.

AWSCognito gốc, arm64: `d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2`.

Đây là SHA-256. Xem manifest để kiểm tra các dữ liệu đóng gói. Phần menu được nghiên cứu trên binary gốc, không phải source code ban đầu.

## Luồng đã xác định

`kgvn` tải `UnityFramework` trước lời gọi khởi tạo UIApplication theo đường bootstrap đã đọc. UnityFramework liên kết AWSCognito. Constructor của thành phần menu đăng ký thông báo launch, sau đó đợi khoảng ba giây trên main queue.

Đường tích hợp tiếp theo:

```text
MenuLoad được tạo/lưu
  → checkAndExecutePaidBlock
  → cấu hình APIClient
  → bộ xác thực gọi continuation
  → continuation đưa công việc lên main queue
  → initTapGes chọn cửa sổ
  → TDMenuController.shared.installInWindow:
```

Continuation này không có tham số dữ liệu xác thực và không có biến capture. Phân tích tham chiếu trực tiếp chưa thấy phần menu đọc vùng BSS trạng thái SDK đã ánh xạ. Truy cập heap qua alias, địa chỉ tính toán và helper gián tiếp vẫn nằm ngoài bằng chứng âm tính này.

## Điều kiện quan trọng

- `installInWindow:` trả về nếu cửa sổ hoặc root controller chưa tồn tại. Đường khởi tạo đã xem không có lần thử lại rõ ràng.
- Bản thử chuyển sang continuation sớm hơn khoảng thời gian người dùng nhập key. Nếu menu không hiện, cần kiểm tra thời điểm cửa sổ sẵn sàng; chưa có quan sát xác nhận lỗi timing trên thiết bị.
- Sửa byte mã làm trang mã không khớp hash đã ghi trong CodeDirectory. Không suy rằng chính byte của CodeDirectory hoặc file CodeResources đã đổi: các blob đó có thể vẫn nguyên nhưng không còn bảo vệ đúng code bên dưới. Việc cài cần ký lại framework và app chứa nó; xem kiểm trang mã thực tế trong tài liệu lỗi cài bản 4.
- Giữ riêng Bundle ID là điều kiện để cài song song trên iOS; khả năng đăng nhập và dịch vụ của từng bản cần được quan sát thực tế.

## Những gì đã được kiểm tra

- Bản thử chỉ đổi một vùng lệnh bốn byte trong AWSCognito; nội dung các mục archive khác được đối chiếu giữ nguyên.
- Đã kiểm tra tính toàn vẹn ZIP và đường chuyển tiếp stack/return/register ở đoạn sửa.
- Đã tải lại IPA thử nghiệm qua trang chia sẻ công khai trong browser context mới và kiểm tra SHA-256 khớp bản local.
- Người dùng sau đó cho biết sử dụng được. Báo cáo này không mở rộng lời xác nhận đó thành việc mọi tính năng đã qua kiểm thử.

## Khi bổ sung quan sát runtime

Ghi bản IPA/hash, iOS, Bundle ID, mục menu được thử, trạng thái trước/sau, kết quả và thao tác tái hiện. Tách lỗi cài/ký, lỗi không hiện menu, lỗi lưu lựa chọn và lỗi riêng của chức năng. Chỉ yêu cầu log liên quan; không đưa mật khẩu, chứng chỉ ký riêng tư hoặc token lên gói chia sẻ.
