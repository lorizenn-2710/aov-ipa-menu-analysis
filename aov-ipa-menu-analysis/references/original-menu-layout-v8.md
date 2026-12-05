# Layout menu gốc: bằng chứng và bản diễn giải v8

Đã đọc lại **12 method UI trên mỗi mẫu primary/A**, tổng cộng 24 khoảng mã,
không sửa hoặc chạy IPA, không gọi endpoint. Không có ảnh runtime để đối chiếu;
vì vậy kết quả này chưa chứng minh giao diện được dựng lại giống từng pixel.

| Mẫu | IPA SHA-256 | Binary SHA-256 |
|---|---|---|
| primary | `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac` | `d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2` |
| A | `06a3aa107a6ad81ad28d266f3c256797c2f877fafea05808ab99d22ae5ee998d` | `ace51eb29b4ebd4aba751cc2c39c19f55e23c72e44654a6d7690cdf0d76b611e` |

Member cả hai là `Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito`;
slice ARM64 ở file offset 0. Địa chỉ dưới đây là VM chưa cộng ASLR, chỉ áp dụng
đúng hash tương ứng. SHA nguồn trước/sau phân tích không đổi.

Raw report ngoài gói skill: `artifacts/reports/original-menu-layout-v8.json`.
Nó giữ method SHA/boundary/file offset, provenance từng scalar, 30 fact được
chọn, 49/57 record argument UI và listing **9.688/6.034 instruction** cho
primary/A. Listing có địa chỉ, mnemonic, operands; không phải source
Objective-C/C++ đã khôi phục. Không dump chuỗi tùy ý hoặc byte binary mẫu.

## Công cụ tái sử dụng

`scripts/inspect_menu_layout.py` dùng parser stdlib hiện có; mặc định chỉ xuất
metadata và fingerprint khoảng mã. `--disassemble` dùng Capstone đã cài,
không tải dependency. Có thể chỉ rõ thư mục module Python bằng
`--capstone-module-dir`. Thiếu Capstone giữ trạng thái `capstone_unavailable`,
không biến metadata thành bằng chứng đã đọc instruction.

```sh
python3 -B aov-ipa-menu-analysis/scripts/inspect_menu_layout.py \
  --ipa '/home/phuc/Bản tải về/83e7b991-1ee4-4da6-a42a-64ed61f3bed0.ipa' \
  --member 'Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito' \
  --disassemble --capstone-module-dir /usr/lib/python3/dist-packages \
  --output /tmp/new-primary-layout.json
```

`--class` và `--selector` lặp được, thay bộ chọn mặc định. `--member` luôn
tường minh; framework cùng tên không chứng minh cùng code. Output phải mới.
Ngân sách: 4–65.536 byte/method, mặc định 32.768; tổng 2 MiB mã, 64 method,
1.024 record scalar/call mỗi cửa sổ. Giữ cờ truncation và unknown. Chỉ quét
ARM64 little-endian có cận `LC_FUNCTION_STARTS` hợp lệ; loại vùng khai báo
`LC_DATA_IN_CODE`, không đoán kích thước hàm cuối hoặc bỏ encryption marker.

## Khoảng method đã đọc

Mỗi ô là **start / byte span**. Span giữa hai function start chưa phải bằng
chứng khôi phục trọn thân hàm nguồn, CFG hoặc đường runtime.

| `TDMenuController` selector | primary | A |
|---|---|---|
| `loadView` | `0x241acd8` / 8016 | `0x249a3f4` / 6092 |
| `layoutMenu` | `0x241dea4` / 3416 | `0x249c608` / 2456 |
| `row:key:frame:` | `0x242155c` / 548 | `0x249f63c` / 512 |
| `slider:key:min:max:frame:` | `0x2421c58` / 496 | `0x249fd00` / 496 |
| `choice:kind:key:frame:` | `0x2421e48` / 2120 | `0x249fef0` / 2120 |
| `dragBubble:` | `0x2420e1c` / 928 | `0x249f2e4` / 856 |
| `dragMenu:` | `0x2420c7c` / 416 | `0x249f144` / 416 |
| `buildPage` | `0x2423124` / 16552 | `0x24a1424` / 5044 |
| `buildPickerWithTitle:remote:` | `0x242b9ac` / 2928 | `0x24a6098` / 2924 |
| `layoutPicker` | `0x2427f28` / 920 | `0x24a3114` / 920 |
| `setMenuVisible:` | `0x241fbf0` / 1484 | `0x249e67c` / 1372 |
| `selectTab:` | `0x24211bc` / 928 | `0x249d470` / 928 |

Cả 24 cửa sổ lần chạy này giải mã đủ số byte và không bị cắt bởi ngân sách.
Điều đó chưa chứng minh mọi instruction được thực thi hoặc mọi giá trị động
đã resolve. Method SHA và từng listing nằm trong raw report.

## Palette, kích thước và tương tác có số liệu

| Bằng chứng primary | Giá trị argument đã nối | Site |
|---|---|---|
| `colorWithWhite:alpha:` trong loadView | white `0.115`, alpha `1` | `0x241afb8` |
| `colorWithWhite:alpha:` trong loadView | white `0.38`, alpha `1` | `0x241b0b4` |
| Layer radius / border width | `14` / `1` | `0x241b040` / `0x241b08c` |
| RGBA dark card construction | `(0.15,0.16,0.18,1)` | `0x241b770` |
| Mono system font | `10` pt; weight unknown | `0x241b4c4` |
| System font | `12` pt; weight unknown | `0x241b828` |
| Choice fonts / minimum scale | `10.5` pt, `11.5` pt / `0.9` | `0x24221ac`, `0x2422364` / `0x2422404` |
| Bubble / aimBubble frame size | `34.6666666667 × 34.6666666667` pt | `0x241e238` / `0x241e2a4` |
| Long press duration / movement | `0.35` s / `12` pt | `0x241c424` / `0x241c438` |
| Picker backdrop | white `0`, alpha `0.45` | `0x242ba48` |
| Picker card / radius | RGBA `(0.15,0.16,0.18,1)` / `18` | `0x242bc24` / `0x242bcac` |
| Picker table row height | `66` pt | `0x242c194` |

A có cùng các palette/radius/bubble/picker-row tương ứng được đối chiếu trong
JSON. Không coi mọi receiver của một call màu/font đã được xác định class:
tool nối selector và scalar theo ARM64 ABI, còn receiver vẫn unresolved.
Vai trò bubble được kiểm thêm bằng getter `bubble`/`aimBubble` liền trước
frame call. **Accent RGB riêng cho toàn menu chưa resolve chắc**, không tự
gán một màu xanh là màu nguyên bản.

Các phần frame cố định trong `layoutPicker` primary:

- Title: `x=16, y=12, height=34` tại `0x2428120`; width động.
- Close control: `y=8, width=44, height=42` tại `0x2428170`; x động.
- Search: `x=8, y=50, height=50` tại `0x24281b8`; width động.
- Catalog status: `x=12, y=101, height=26` tại `0x2428230`; width động.

Keyboard, bounds và state tham gia phần còn lại; không suy thành screenshot
cố định từ các số này. Gesture methods có listing riêng để đọc tiếp, nhưng
chưa khái quát đủ mọi nhánh clamp/drag/animation thành hành vi runtime.

## Pseudocode phần geometry đã lần được

Đây là **bản diễn giải bằng tay từ cửa sổ ARM64**, không phải file source gốc
hay output tự động của decompiler. `W/H` là width/height bounds, `T/L/B/R` là
safe-area insets. Công thức này mô tả đường tính layout được review, không
bao trùm mọi nhánh giữ vị trí kéo hoặc frame đang animation.

Primary, `0x241dfe0..0x241e1d0` trong `layoutMenu`:

```text
AW = max(W - L - R, 1)
AH = max(H - T - B, 1)
panelW = min((W > H ? 0.76*W : AW-16), AW-16, 680)
panelH = min(0.86*AH, 365)
sidebarW = panelW >= 590 ? 86 : 80
if bounds_or_insets_changed:
    panelX = L + (AW-panelW)/2
    panelY = T + (AH-panelH)/2
    settleMotion()
    panel.frame = (panelX, panelY, panelW, panelH)
```

A, `0x249c6b0..0x249c898`:

```text
AW = max(W - L - R, 1)
AH = max(H - T - B, 1)
panelW = max(min((W > H ? 0.62*W : AW-24), AW-24, 520), 1)
panelH = max(min(0.88*AH, 480), 1)
headerH = panelW >= 500 ? 58 : 90
if bounds_or_insets_changed:
    panelX = L + (AW-panelW)/2
    panelY = T + (AH-panelH)/2
    settleMotion()
    panel.frame = (panelX, panelY, panelW, panelH)
```

Primary thiên về sidebar; A dùng header/tab line khác. Không gộp hai layout
thành một bản được gọi “y chang”. Việc dùng geometry này trong app mới vẫn
cần kiểm màn hình nhỏ, rotation, scene, safe area và accessibility thực tế.

`buildPickerWithTitle:remote:` có trình tự đã quan sát: dựng shade/card,
title/close/search/table, đặt delegate/dataSource và rowHeight, gắn UI,
`layoutPicker`, rồi đường refresh catalog/status khi phù hợp. Các callback,
data provider và nội dung catalog động chưa được tái tạo đầy đủ bởi listing.

## Bằng chứng, lựa chọn dựng lại và phần unknown

| Phần | Đã thấy trong code | Lựa chọn renderer mới | Chưa chứng minh |
|---|---|---|---|
| Màu/radius | Palette và các argument ở bảng | Có thể dựng compact dark theo số đã thấy | Giống pixel, mọi receiver, accent toàn menu |
| Geometry | Hai công thức và sidebar/header khác nhau | Chọn rõ preset primary/A hoặc layout riêng | Mọi trạng thái kéo/animation/scene |
| Font/bubble | Có 10–12 pt, bubble 34.67 pt | Font 12–24 pt, hit target lớn hơn là thay đổi để dễ đọc/chạm | Không được gọi adaptation là kích thước gốc |
| Controls | Row/slider/choice factory và UI state | Schema cùng callback do app sở hữu | Chức năng game chỉ từ nhãn/key |
| Source | Machine-code listing và metadata có hash | Source nguyên gốc mới theo mô hình đã hiểu | Khôi phục source ban đầu hoặc menu standalone |

Không đọc preference của IPA gốc để chạy renderer mới. Không nâng những control
game/provider chưa giải thành chức năng đã hoạt động. Danh mục menu lịch sử,
state và bounds chỉ là căn cứ nghiên cứu, không thay adapter của app.

## Kiểm chứng

Đã chạy **14 regression**; cả 5 ca optional Capstone chạy thật trên fixture
ARM64, chỉ giải mã instruction, không thực thi chúng:

```sh
cd aov-ipa-menu-analysis/scripts
PYTHONPATH=/usr/lib/python3/dist-packages PYTHONDONTWRITEBYTECODE=1 \
  python3 -B -m unittest test_menu_layout -v
```

Các ca gồm metadata khi thiếu Capstone, thiếu cận hàm, encryption marker,
nguồn đổi, schema/budget/label, lỗi archive/output, FMOV/bitcast double,
volatile FP bị hủy qua call, loại data-in-code và cửa sổ bị cắt. Nếu Capstone
không nằm trên Python search path, năm ca giải mã được đánh dấu skip rõ.
Chưa có kiểm thử iOS hoặc so ảnh để xác nhận layout/gesture trên thiết bị.
