# Tổng hợp menu native

## Phạm vi và cách đọc

Mẫu có năm tab được xác định từ nhánh dựng trang: **MAIN, AIMBOT, MODSKIN, AUTO, MACRO**. `TDMenuController` có 153 phương thức, gồm cả getter/setter; con số này không đồng nghĩa có 153 tính năng độc lập.

Danh mục kèm theo giữ 254 chuỗi liên quan menu, gồm nhãn, khóa, ghi chú và trường dữ liệu. Bảng cấu hình lọc được 59 khóa literal từ các đường đọc/ghi đã chọn. Đây là kiểm kê tĩnh, chưa phải xác nhận toàn bộ chức năng đã chạy đúng trên iOS.

- `menu-catalog.json`: chuỗi, tham chiếu và các nhánh trang.
- `menu-structure.json`: lớp, selector, callback và các đoạn UI đã đọc.
- `menu-state.json`: khóa cấu hình, API đọc/ghi, notification và các cặp label/key được trace.
- Địa chỉ trong các tệp này là địa chỉ VM chưa cộng ASLR của binary gốc, trừ trường ghi rõ là file offset.

Các cặp nhãn/khóa dưới đây có bằng chứng cùng nhánh dựng UI hoặc lời gọi factory. Bảng JSON phân biệt việc nối trực tiếp với kết quả trace tuyến tính còn cần xác minh đường điều kiện. Mô tả ý nghĩa theo nhãn không được thay thế cho việc đọc implementation phía game.

## 1. Bộ khung và tương tác chung

`MenuLoad` có hai phương thức tích hợp: `checkAndExecutePaidBlock` và `initTapGes`. `TDMenuController.shared` cung cấp controller dùng chung; `installInWindow:` gắn UI vào cửa sổ.

Các nhóm phương thức chính:

| Nhóm | Selector/trạng thái liên quan |
|---|---|
| Dựng/định vị | `loadView`, `layoutMenu`, `lastSafeInsets`, `lastSize`, `layingOut` |
| Mở/đóng | `toggleMenu`, `closeMenu`, `setMenuVisible:`, `menuRequestedVisible`, `menuTransitionToken` |
| Nút nổi | `bubble`, `aimBubble`, `dragBubble:`, `toggleAim` |
| Di chuyển panel | `dragMenu:`, `dragStart`, `touchStart` |
| Đổi trang | `selectTab:`, `buildPage`, `clearHiddenPageContent`, `tabIndex`, `scrollOffsets` |
| Điều khiển | `row:key:frame:`, `slider:key:min:max:frame:`, `choice:kind:key:frame:`, `combo:enabled:kind:key:frame:stars:`, `autoSlider:enabled:caption:key:frame:` |
| Làm mới | `refreshState`, notification thay đổi cấu hình |
| FPS | `fpsChanged:`, khóa `RavenMenuFPS`; chưa xác nhận đó là giới hạn FPS của toàn bộ game |
| Capture | có `toggleCapture` và `TDCaptureHost`; bảng này chỉ ghi nhận UI/metadata, chưa khẳng định tác dụng ẩn nào |

Property về vị trí, trang và animation là trạng thái controller. Chỉ coi một giá trị được lưu lâu dài khi tìm thấy đường lưu tương ứng.

## 2. MAIN

| Nhãn/nhóm UI | Khóa hoặc handler | Logic UI/cấu hình đã nhận diện |
|---|---|---|
| Hack Map | `HackMap` | Row dùng khóa này; có đường đọc bool |
| Thông Tin Trận | `TDMatchInfo` | Row và đường nạp trạng thái; có xử lý khóa cũ `TDMatchAlertTrial` trong phần cấu hình |
| Cam Xa | `CameraHeight` | Slider và đường đọc float; chưa khẳng định đơn vị hoặc công thức camera |
| Hiện Hồi Chiêu | `showcd` | Row và đường đọc bool |
| Kiểu hồi chiêu | `TDCooldownStyle`, `cooldownStyleChanged:` | UI có Style 1/Style 2; handler truyền `selectedSegmentIndex + 1` cho helper ghi số |
| Check Profile | `TDCheckProfile` | Row và đường đọc bool |
| Fake Name | `TDFakeNameEnabled` | Bật/tắt gắn với ô tên và lựa chọn phạm vi |
| Tên nhập | `TDFakeNameText`, `fakeNameInputChanged:`, `editFakeNameEnabling:` | Có xử lý nhập/kiểm tra văn bản trước khi ghi; không suy diễn tên hiển thị lên server |
| Phạm vi đổi tên | `TDFakeNameScope`, `fakeNameScopeChanged:` | Nhãn lựa chọn “Đổi tất cả”, “Đổi bản thân” |
| Đổi giọng mic | `TDVoiceMode`, picker kind `voice` | Lựa chọn qua bộ chọn; mô tả UI nhắc các giọng nữ, nam, robot, tắt và việc bật mic |
| Đăng Xuất | `logoutPressed` | Xử lý file phiên chơi local `beetalk_session.db`, rồi thông báo thành công; chưa có bằng chứng đây là đăng xuất key APIClient |
| Kiểm Tra Lịch Sử Tố | `complaintHistoryPressed` | Phương thức chuyển tiếp bằng nhảy đuôi; implementation phía sau chưa được giải thích đầy đủ |
| Telegram/Discord/Website | `socialIcon:` và action liên quan | Mục liên kết ngoài; không mở link khi kiểm kê |

Không suy diễn tác động thực tế của Hack Map, Check Profile hoặc đổi tên chỉ từ tên điều khiển và khóa.

## 3. AIMBOT

| Nhãn UI | Khóa | Logic được nhận diện |
|---|---|---|
| Bật AIM | `AimSkill` | Cấu hình bật/tắt chính; `toggleAim` đọc rồi gửi giá trị mới tới helper ghi số |
| Hiện nút AIM | `TDAimVisible` | Trạng thái hiển thị nút nổi riêng; ghi chú UI phân biệt việc ẩn nút với việc tắt AIM |
| Chọn mục tiêu | `AimType`, kind `aim` | Choice/picker; chưa tái dựng thuật toán chọn mục tiêu |
| Chọn tướng | `heroset`, kind `heroes` | Choice/picker theo dữ liệu lựa chọn |
| Aim Skill | mẫu `AimSkill%d`; các khóa `AimSkill1`, `AimSkill2`, `AimSkill3` xuất hiện trong trạng thái | Có các tùy chọn kỹ năng riêng |
| Khoảng cách | `KhoangCach` | Slider, đọc float |
| Độ lệch | `DoLechAim` | Slider, đọc float |

Không gán default, đơn vị, phạm vi slider hoặc hiệu quả ngắm khi chưa có bằng chứng tương ứng. Skill này không coi việc có cấu hình là chứng minh thuật toán bên dưới hoạt động.

## 4. MODSKIN

| Nhãn/nhóm UI | Khóa bật | Khóa lựa chọn/handler |
|---|---|---|
| Mod Skin | `ModSkin` | Row chính; phần khởi tạo có tham chiếu các khóa cũ `Unlockskin`, `Unlockskin2`, `Unlockskin3` |
| Đổi skin trong trận | trạng thái view chuyên dụng | `TDInMatchSkinView`, `TDInMatchSkinChoice`, `openSkinPicker:currentSkin:selection:` |
| Thông Báo Hạ | `TDKillEnabled` | `TDKillID`, kind `kill` |
| Nút Bấm | `TDButtonEnabled` | `TDButtonID`, kind `buttons` |
| Mod Lính | `TDMinionEnabled` | `TDMinionID`, kind `minions` |
| Mod VIP 10 | `TDVip` | Row |
| Mod Rank | `TDRankEnabled` | `TDRankIndex`, kind `ranks` |
| Top Hero | `TDTopEnabled` | `TDTopIndex`, kind `top` |
| Giá trị sao | — | `TDStars`, `editStars`; liên quan nút/phụ kiện lựa chọn, không suy diễn ảnh hưởng server |
| Mod File | action | Row mang định danh hành động `action-mod-file`; chưa tái dựng đầy đủ mọi tác động file |
| Xóa Mod File | action | `confirmRemoval` tạo xác nhận “Xóa Mod File?” với “Xóa”/“Hủy”; xem ghi chú hành động để biết giới hạn đã phân tích |
| Mod Sảnh | action | `pickLobby`, document picker và `documentPicker:didPickDocumentsAtURLs:`; UI yêu cầu chọn video từ Tệp |

Các lớp lựa chọn skin có trường hero/skin/config ID, epoch và trạng thái press; các tên này cho thấy cần kiểm tra snapshot/selection hợp lệ. Không suy rộng thành cơ chế thay tài nguyên game khi chưa lần tới implementation.

## 5. AUTO

| Nhãn UI | Khóa | Quan hệ cấu hình |
|---|---|---|
| Auto Trừng Trị | `AutoTrungTri` | Toggle chính |
| Bùa | `TTBua` | Tùy chọn trong nhóm trên |
| Rồng / Tà Thần | `TTBosst` | Tùy chọn trong nhóm trên; giữ đúng cách viết khóa |
| Auto Bộc Phá | `AutoBocPha` + `EnemyHP` | Factory ghép bật/tắt với slider mang caption “Máu địch” |
| Auto Băng Sương | `AutoBangsuong` + `mauphutro` | Factory ghép bật/tắt với slider “Máu bản thân” |
| Auto đổi đồ | `TDAutoEquipment` | Toggle chính và các ô trang bị |
| Lựa chọn/thứ tự trang bị | `selectedItemIndices`, `itemEnabledStates` | Có lưu mảng; UI mô tả chạm để chọn, giữ để đổi thứ tự |

Khóa `TTALL` xuất hiện trong nhánh khởi tạo/chuyển trạng thái cũ cùng thao tác ghi `TTBua`, `TTBosst` rồi xóa khóa cũ. Các khóa `checktime`, `fullslot`, `doiitem`, `muaitem` cũng được đọc nhưng chưa được gán chắc chắn cho từng row hiển thị.

Những tên về máu/ngưỡng ở đây là cấu hình UI; chưa xác định đơn vị và mọi điều kiện kích hoạt trong trận.

## 6. MACRO và nội dung theo dữ liệu

Nhánh MACRO dùng các trường dữ liệu `id`, `name`, `enabled`, `group`, `type`, `choice`, `toggle`, `available` và tiền tố `mer438:`. Vì danh sách được dựng từ dữ liệu, các trường này không phải tên từng macro.

`MERMenuSettings85` có các đường `bind`, `changed:`, `saveNow`; cấu hình dictionary sử dụng khóa `MER.EightHeroes438.Settings`. Tài liệu chỉ ghi những nhãn/provider đã tìm thấy trong bằng chứng kèm theo. Phần chưa giải được phải giữ trạng thái unknown, không tự tạo danh sách macro hoặc công dụng.

Nhánh MACRO gọi provider tại `0x24d5f2c` từ `0x2425920`; một helper tiếp theo tại `0x24d6bd8` được gọi từ `0x2425b1c`. Provider đọc trạng thái và tập dữ liệu trong bộ nhớ. Những địa chỉ này là điểm tra cứu UI theo hash mẫu; chúng chưa cung cấp một danh sách tên macro đầy đủ được chứng minh từ file tĩnh.

## 7. Picker, catalog và ảnh

- `openPicker:key:title:` và `buildPickerWithTitle:remote:` là các entry UI chung.
- Có `choices`, `filtered`, `choiceKey`, `pickerKind`, callback table/search và xử lý bàn phím.
- `TDChoiceCell` có ảnh/URL đại diện và subscription; `prepareForReuse`/`dealloc` thuộc vòng đời cell.
- `TDImageCache`, `TDImageJob`, `TDImageSubscription` có queue, pending/task, revision và hủy/hoàn thành.
- `TDRemoteCatalogStore` có dữ liệu catalog thay đổi và các phương thức làm mới; dữ liệu lựa chọn từ xa có thể khác snapshot tĩnh.
- Chỉ có thể khẳng định mục nào được đưa vào picker khi có dữ liệu tương ứng. Không mở API hoặc tải tài nguyên chỉ để giải thích menu.

## 8. Luồng cấu hình và notification

Đường chung được thấy:

```text
điều khiển UI
  → handler hoặc callback
  → helper đọc/ghi cấu hình theo key
  → NSUserDefaults / trạng thái trong bộ nhớ
  → một số nhánh phát TDFeatureStateDidChange
  → refreshState / dựng lại phần hiển thị liên quan
```

Ví dụ có bằng chứng:

- `TDSlider.change` lấy `key` và `slider.value`, gửi tới helper ghi số.
- `cooldownStyleChanged:` đổi index UI thành giá trị style bắt đầu từ 1.
- `fpsChanged:` ghi thông qua helper với khóa `RavenMenuFPS`.
- `toggleAim` dùng `AimSkill`; việc hiển thị aim bubble là một trạng thái riêng.
- Các helper phát `TDFeatureStateDidChange`; không coi mọi thay đổi đều phát notification nếu chưa thấy nhánh đó.
- Phần bootstrap có version/migration marker như `TDControlDefaultsVersion`, `TDAimDirectionDefaultApplied`.

Tên helper trong bảng là tên mô tả của người phân tích, không phải symbol nguồn đã khôi phục. Trace tuyến tính có thể mất chính xác qua nhánh/loop; `menu-state.json` giữ giới hạn này.

## 9. Bằng chứng runtime và phần còn thiếu

Người dùng báo bản thử dùng được. Chưa có kiểm thử độc lập từng tab/tính năng trên iOS, chưa có replay mọi giá trị slider hoặc xác nhận tác động phía server/game.

Những phần cần bổ sung khi có quan sát hoặc source:

- Default, min/max và điều kiện hợp lệ còn thiếu của từng điều khiển.
- Danh sách MACRO/provider hoặc lựa chọn từ xa khi chưa resolve được.
- Implementation phía sau các handler chuyển tiếp và các tính năng tác động game.
- Thời điểm root controller sẵn sàng, menu gắn lại sau thay cửa sổ và hành vi khi mở lại app.
- Tác động chi tiết của thao tác import/xóa tệp khi chỉ mới xác định được UI/entry.

Ghi trạng thái unknown là kết quả phân tích hợp lệ. Không đổi nó thành lời khẳng định hoàn chỉnh chỉ vì đã tìm thấy tên hàm hoặc nhãn.
