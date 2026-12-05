# Menu Study: lỗi khởi động, chức năng và kiểm chứng V2

## Tách hiện tượng trước khi sửa

| Hiện tượng | Bằng chứng/đường mã hiện có | Kiểm tra tiếp có ích |
| --- | --- | --- |
| Không cài hoặc văng trước UI | Chèn làm đổi executable/plist; audit báo chữ ký cũ không khớp | Ký cả framework/app, xem lỗi cài hoặc crash đúng bản; CRC ZIP không xác nhận chữ ký |
| Không có log module_loaded | Constructor dispatch bootstrap lên main queue | Kiểm dependency/framework/signing và khả năng main queue chạy; thiếu log không tự chứng minh constructor chưa chạy |
| module_loaded rồi configuration_missing/feature_manifest_missing | Bootstrap cần menu.json/features.json trong bundle framework | Đối chiếu resource đã ký/đóng gói, tránh chỉ chép binary framework |
| install_failed với lỗi schema/manifest | Registry kiểm ID/type/handler và restore trước install | Xem domain/code; JSON thêm nhãn không tạo handler; không sửa bằng retry vô hạn |
| Menu không xuất hiện sau splash dài | Loader dò ở 0/0.25/0.75/1.5/3/6 giây; lifecycle event mới mở vòng mới | Nếu host đổi sau 6 giây mà không có event, có thể bỏ lỡ; cần trace lifecycle, chưa có repro iPhone |
| Menu mất hoặc nút không nhận sau host đổi | Callback yêu cầu active/visible host và owned layer còn gắn | Kiểm host/root/layer thực tế; cùng root object chưa chứng minh overlay còn attached |
| Menu cũ và mới chồng nhau | AWSCognito gốc được giữ nguyên; NativeMenuKit thêm riêng | Xác định bubble thuộc module nào, vị trí/touch; chưa xác nhận collision trên máy thật |
| Một control bị từ chối hoặc không lưu | Handler phải accepted, value đúng type/range, context hợp lệ | Kiểm callback/error; không persist action; không coi UI đổi nhãn là game đã đổi |
| Hotfix đọc được nhưng chức năng sai/văng | Structural parse không kiểm VM opcode/type signature/IDMAP | Dùng runtime đúng build, baseline và decode đã xác minh; không dùng bảng opcode upstream trực tiếp |
| Vào sảnh bị khóa tài khoản | User report của xlrvyhx/V2; NSMOD chưa áp dụng | Chưa có bằng chứng nguyên nhân. Phân biệt quyết định từ trước và trạng thái client thực cài; không gọi các lỗi UI bên trên là nguyên nhân ban |

Các hàng về host/timing là tình huống suy ra từ code, không phải lỗi đã tái hiện
trên iPhone. Không tạo bản sửa core hoặc hứa hết ban chỉ dựa vào bảng này.

## Tính năng V2 có implementation

V1 giữ nguyên source. V2 dùng `NMKStudyFeaturesV2.m`, `menu.study-v2.json` và
`features.study-v2.json`; compile một feature factory duy nhất.

Tổng cộng tám handler: caption, visible, opacity, increment, reset, font size,
palette và elapsed display. Ba handler mới chỉ tác động view do module sở hữu.
Font 12–24, palette ba lựa chọn, timer mặc định tắt. Namespace V2 riêng để giữ
thiết lập V1. Bộ đếm thuộc session, action không được replay khi restore.

Timer dùng weak state trong block, tick mỗi giây với tolerance 0.2; chỉ cập nhật
khi app active và label hiển thị. Tắt control hoặc invalidate context sẽ dừng
timer trên main thread. Số giây đo bằng monotonic system uptime trừ thời điểm
tạo state, là thời gian trôi qua của phiên kể cả thời gian nền, không phải FPS,
thời gian CPU, thời gian trận hay uptime của game server.

Quản lý vòng đời dựa trên tài liệu [Apple Timer](https://developer.apple.com/documentation/foundation/timer)
và [invalidate](https://developer.apple.com/documentation/foundation/timer/invalidate%28%29).
Điều kiện scene cần đối chiếu [UIScene](https://developer.apple.com/documentation/uikit/uiscene).

## Build và chèn có thể tái kiểm

Lần V2 đã compile/link framework và hai app demo thành công, compiler không có
diagnostic. 26 Python test thuộc `test_native_menu`, `test_menu_schema_v8`,
`test_build_native_menu` đạt; chúng kiểm schema/tooling, không chạy UIKit hay
timer trên iOS. Chưa chạy XCTest, ký hoặc cài thiết bị.

Framework SHA-256:
`a64a52afcf9d9e4d4184df7c9db1bf691f740dd97c4f08e1bdf6d34c7082103d`.
IPA nguồn nhẹ + module V2 SHA-256:
`01c5608a021a07a6da4dcb3a2a1fe65eef7ff19c743f0530f904e00027bfeee2`.
Report tại `artifacts/builds/nsmod-native-study-light-v2/embedding-verification.json`:
CRC/hash member đạt, nguồn không đổi, output cần ký lại, runtime chưa xác minh.

Thay cặp source/config/manifest trong lệnh build của guide NSMOD bằng ba file V2
ở trên. Dùng output mới `artifacts/builds/nsmod-native-study-v2`; app demo dùng
`artifacts/builds/nsmod-native-study-demo-v2`. IPA game vẫn lấy nguồn bản nhẹ gốc,
không chèn chồng lên output V1. Output cần ký lại.

Trước khi gọi tính năng đã hoạt động trên máy thật, kiểm: hiện/ẩn menu, text
Unicode dài, hai mức font, ba màu, alpha biên, timer bật/tắt, rời/quay lại app,
đổi scene/host, xóa module và kiểm timer dừng. Compile/link hoặc Python schema
test không thay thế các phép thử UIKit đó. Không ghi dữ liệu tài khoản/key vào log.
