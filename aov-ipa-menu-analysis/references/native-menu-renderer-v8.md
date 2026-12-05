# NativeMenuKit renderer bản 8

Core UIKit vẫn dùng API install/uninstall và callback đồng bộ của bản 7.
`currentValues` vẫn là snapshot preference/default hợp lệ, không tự áp dụng
chức năng host. API mới `+validatedConfigurationFromData:error:` chỉ kiểm
schema trên main thread, không đọc preference, cài UI hoặc gọi callback.

## Schema tương thích phiên bản 1

Các cấu hình cũ vẫn hợp lệ. Root có thêm dictionary `appearance` tùy chọn;
unknown key bị từ chối. Sáu key được hỗ trợ:

| Key | Giá trị/default |
|---|---|
| `style` | `system` (mặc định), `compact-dark`, `primary-study` |
| `accent_color` | ASCII `#RRGGBB`, mặc định `#007AFF` |
| `panel_width` | Số hữu hạn 260..600, mặc định 420 |
| `panel_height` | Số hữu hạn 240..800, mặc định 580 |
| `font_size` | Số hữu hạn 12..24, mặc định 17; font cơ sở có scaling Dynamic Type giới hạn 36pt |
| `bubble_size` | Số hữu hạn 40..80, mặc định 48 |

Boolean không phải số kích thước. `primary-study` từ chối field
`panel_width`/`panel_height` tường minh vì preset có công thức responsive
riêng; không âm thầm bỏ qua override.

Item có thêm `enabled` boolean, mặc định true. `disabled_reason` chỉ được
xuất hiện khi `enabled=false`; nếu có phải là chuỗi không chỉ whitespace,
1..160 đơn vị UTF-16. Item disabled vẫn hiện grayed cùng lý do (hoặc
"Unavailable"), không gọi callback kể cả bị gửi event bằng code.
`currentValues` vẫn chứa preference của item disabled; adapter không được
tự áp dụng các chức năng đã disabled từ snapshot này.

Type mới `text` có `default` string và `max_length` integer 1..256 bắt buộc.
Độ dài tính theo UTF-16, không theo số code point; emoji thông thường có thể
chiếm hai đơn vị. Chuỗi rỗng hợp lệ. Từ chối C0/C1 control, CR/LF, NEL và
U+2028/U+2029. Không trim, thay chuẩn Unicode hoặc lấy clipboard. Commit
khi `EditingDidEnd`; Return chỉ resign responder, đường commit vẫn dùng
cùng handler. Preference text là dữ liệu không nhạy cảm, không dùng cho key,
token hoặc mật khẩu.

Choice mở rộng thành 2..256 option unique, mỗi chuỗi tuân quy tắc title
1..100 UTF-16 và không chỉ whitespace. State/callback vẫn là index gốc
zero-based; tìm kiếm không đổi ý nghĩa index.

## Giao diện và state phiên

- `system`: tab ngang, palette UIKit; `compact-dark`: sidebar dọc và kích
  thước cấu hình được; `primary-study`: sidebar và hình học đã giải từ
  binary primary, cùng palette nghiên cứu.
- Panel kéo bằng header và bubble kéo riêng; cả hai clamp vào safe area.
  Close không xóa state. Tab được chọn và offset cuộn từng tab giữ trong
  controller qua tương tác/đóng/mở, không ghi vào UserDefaults. Thay host
  reset vị trí panel/bubble để phù hợp hệ tọa độ mới.
- Callback accepted/declined cập nhật control tại chỗ, không phá cả cây row
  sau mỗi thao tác. Host declined giữ preference/control trước đó.
- Choice dùng table modal có `UISearchController`, lọc không phân biệt hoa
  thường/dấu. Checkmark và callback dùng index mảng ban đầu. Cancel không
  đổi state. Không thay UIWindow/root; không present chồng modal khác của
  host. Menu chỉ dismiss picker nó sở hữu và bỏ ownership khi swipe-dismiss.
- Textfield single-line có kiểm giới hạn khi sửa. Keyboard notifications
  chuyển frame theo coordinate space của screen/window thực tế, intersect
  body scroll, cập nhật content/indicator inset và đưa field đang sửa vào
  vùng thấy được. Gỡ observer khi uninstall/dealloc. Uninstall không commit
  một bản text đang sửa dở thành side effect host.

## Preset primary-study và giới hạn giống mẫu

Với W/H là bounds host, AW/AH là kích thước safe area (ít nhất 1):

```text
panelW = min(W > H ? .76*W : AW-16, AW-16, 680)
panelH = min(.86*AH, 365)
sidebarW = panelW >= 590 ? 86 : 80
```

Core thêm clamp 0 cho bounds quá nhỏ/chuyển tiếp và giảm sidebar ở chiều
rộng cực nhỏ. Palette nghiên cứu: nền white .115 alpha 1; viền white .38,
dày 1; header RGB (.15,.16,.18); radius panel 14. Màu/font/icon thực tế chưa
được xác minh bằng screenshot. Bubble gốc nghiên cứu khoảng 34.67pt và một
số font 10..12pt; kit cố ý dùng bubble >=40/font cơ sở >=12 và control
>=44pt để dễ thao tác. Header/tab/control/picker của kit là code mới, không
phải copy mọi class/layout/animation của mẫu. Không gọi preset giống pixel
hoặc tái tạo toàn bộ chức năng game.

Các công thức khác của mẫu A không được gán sang primary. Giá trị nghiên
cứu và địa chỉ/provenance xem báo cáo UI v8 do workflow nghiên cứu lưu riêng.

## Kiểm chứng

`NMKMenuController.m` đã được cross-compile thật bằng Clang 11.1.0,
iPhoneOS SDK 16.5, target ARM64 iOS 13, ARC/blocks, `-Wall -Wextra`, không
warning. Kết quả compile không phải kiểm iPhone, signing hoặc visual QA.

`NMKMenuControllerTests.m` hiện có 15 XCTest, gồm schema/type/duplicate,
appearance/preset, UTF-16/control characters, accepted/declined persistence,
disabled callback, 256 choices, public validator, search index mapping và
tab/scroll phiên. Các ca legacy-host được gate và phải báo skip khi môi
trường không phù hợp. XCTest này chưa được compile/chạy trong lượt Linux;
không tính số ca source thành số ca đã pass.

Ca thiết bị còn cần: tìm kiếm/Cancel/swipe picker trên iPhone/iPad; keyboard
floating/docked; nhập tiếng Việt/IME và emoji; safe area/xoay/Stage Manager;
Dynamic Type/VoiceOver; callback từ chối; uninstall lúc text đang sửa; đổi
scene/host và scene disconnect. Các nguồn UIKit chính thức:
[UISearchController](https://developer.apple.com/documentation/uikit/uisearchcontroller/searchresultscontroller),
[UISearchResultsUpdating](https://developer.apple.com/documentation/uikit/uisearchresultsupdating).
