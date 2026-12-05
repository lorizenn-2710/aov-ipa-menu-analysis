# Nghiên cứu code UI, cấu hình và provider — bản 6

## Phạm vi bằng chứng mới

Đợt này đọc lại **ba IPA unique** theo SHA-256, không thực thi app, gọi API,
thay IPA hoặc chạy rebuilder. Hai tên tệp của A trước đây vẫn chỉ là một mẫu
nếu nội dung trùng hash. Nghiên cứu tập trung vào UI/layout/state/picker/cache;
không phân tích thân xác thực, game hook hoặc cơ chế né phát hiện.

| Mẫu | SHA-256 IPA | Member phân tích | SHA-256 binary |
|---|---|---|---|
| primary | `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac` | `Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito` | `d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2` |
| A | `06a3aa107a6ad81ad28d266f3c256797c2f877fafea05808ab99d22ae5ee998d` | `Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito` | `ace51eb29b4ebd4aba751cc2c39c19f55e23c72e44654a6d7690cdf0d76b611e` |
| B | `5c311bf27320e7b7b016d00b359e897bcd15342ea8afdee691d32601f01bdc82` | `Payload/kgvn.app/Frameworks/AWSS3.framework/AWSS3` | `eaf3320a922ba693b3630c6398ffc8101b4634a4a35acb3106052170b51a5fae` |

Các binary đã đọc là slice ARM64 tại file offset `0`. Số function start đọc
được lần lượt là **4.399 / 2.956 / 5.976**; đây không phải số tính năng menu.
Hash toàn nguồn được kiểm trước và sau phân tích và giữ nguyên cả ba mẫu.

Báo cáo máy đọc được ở `artifacts/reports/menu-core-research-v6.json` ngoài
gói skill, giữ 90 method Objective-C cùng 2 helper cấu hình gọi trực tiếp.
Trong đó 89 span method được quét đầy đủ và 1 span renderer được cắt theo
ngân sách. Mọi byte trong cửa sổ đã quét đều được Capstone giải mã thành lệnh.
Không đồng nhất độ phủ cửa sổ này với độ phủ đường thực thi.

## Phương pháp và mức tin cậy

- Parser hiện có đọc metadata Objective-C và `LC_FUNCTION_STARTS`. Điểm cuối
  dùng function start kế tiếp; đó là ranh giới mã trên đĩa, chưa phải thân hàm
  nguồn C/Objective-C/C++ đã phục hồi.
- Capstone **5.0.7**, Python **3.14.4**, chỉ giải mã ARM64 tĩnh. Mỗi record giữ
  sample/hash/member/slice, method, start/end, file offset, byte hash, số lệnh,
  selector reference và cạnh `BL`/nhánh đuôi trực tiếp.
- Stub API được nối bằng symbol/indirect-symbol table. Một số lời gọi
  `objc_msgSend` được nối với selector khi theo được thanh ghi `x1` trong
  basic block. Receiver class vẫn `unresolved`; selector trùng tên chưa xác
  định duy nhất implementation nhận thông điệp.
- Trạng thái thanh ghi bị bỏ qua tại ranh giới nhánh/call hoặc lần ghi không
  giải được. Không thực hiện CFG, chứng minh tính khả thi của nhánh, hoặc
  khôi phục toàn bộ block/virtual-call/C++ provider.
- Chỉ ghi literal cấu hình được chọn trước và metadata; không dump chuỗi tự
  do, URL, key, token hoặc entitlement thô.

Các nhận định dưới đây là `code_reference`, hoặc `inferred` khi ghi rõ. Không
có bằng chứng runtime iOS mới trong đợt này.

## 1. Menu native: controller có vòng đời, không phải một view rời

| Method | primary: start / byte span | A: start / byte span | Code đã quan sát |
|---|---|---|---|
| `TDMenuController.loadView` | `0x241acd8` / 8.016 | `0x249a3f4` / 6.092 | Dựng view/control, target-action, gesture và observer cho state/catalog/keyboard |
| `installInWindow:` | `0x241d54c` / 656 | `0x249c014` / 628 | `rootViewController`, `loadViewIfNeeded`, tháo parent cũ, child-controller containment, layout/refresh |
| `layoutMenu` | `0x241dea4` / 3.416 | `0x249c608` / 2.456 | Đọc bounds/safe area, trạng thái kích thước/inset và cờ đang layout; có nhánh dựng lại trang và layout picker |
| `setMenuVisible:` | `0x241fbf0` / 1.484 | `0x249e67c` / 1.372 | Ghi requested visibility, dựng/xóa nội dung, dismiss picker, làm mới và animation completion |
| `selectTab:` | `0x24211bc` / 928 | `0x249d470` / 928 | Giữ offset cuộn, đổi trạng thái tab, đóng picker rồi build page; đường lưu tab khác nhau |
| `refreshState` | `0x241ebfc` / 1.400 | `0x249dc64` / 656 | Cập nhật UI từ trạng thái: nhãn, giá trị accessibility, title/color và nội dung con |
| `keyboardChanged:` | `0x2427da8` / 384 | `0x24a2f94` / 384 | Đọc notification, đổi hệ tọa độ rect, cập nhật keyboardTop rồi layout picker |
| `clearHiddenPageContent` | `0x241f568` / 560 | `0x249e02c` / 532 | Xét hidden/requested state, dọn animation/subview và cập nhật menuActive của view con |

Ví dụ cạnh dispatch tĩnh cụ thể trong `installInWindow:`:

- primary: `addChildViewController:` tại `0x241d660`,
  `didMoveToParentViewController:` tại `0x241d780`,
  `layoutMenu` tại `0x241d790`, `refreshState` tại `0x241d7a0`.
- A: các selector tương ứng tại `0x249c11c`, `0x249c23c`, `0x249c24c`,
  `0x249c25c`.

**Suy luận kiến trúc:** khi viết menu mới trong app có source, nên có host
controller quản lý attach/detach và state model riêng; thay đổi kích thước,
safe area, keyboard, foreground và window cần được xử lý ở vòng đời UI.
Nghiên cứu này chưa chứng minh hành vi multi-scene của hai binary cũ.

## 2. Trạng thái hiển thị, trạng thái cấu hình và feature adapter là ba lớp

`setMenuVisible:` có selector `setMenuRequestedVisible:` cùng animation và
build/clear page. Điều này xác nhận có state UI riêng; việc mở panel không
chứng minh cấu hình tính năng hoặc trạng thái cấp quyền đã thay đổi.

Điểm khác nhau có căn cứ giữa hai native sample:

- primary `selectTab:` ghi `tabIndex`, giữ `scrollOffsets` bằng dictionary.
  Trong span quét đầy đủ này không thấy dispatch ghi NSUserDefaults.
- A `selectTab:` gọi `setSelectedTab:` tại `0x249d5ec`,
  `standardUserDefaults` tại `0x249d600`, `setInteger:forKey:` tại
  `0x249d624`, rồi `buildPage` tại `0x249d680`.
- A có `updateTabsAnimated:` (`0x249cfa0`, 1.020 byte) và `tabLine`;
  primary có `navScroll`, `merPage`, `merHUDRoot`, aim bubble và FPS control.
  Đây là khác biệt metadata/code UI, chưa phải so sánh chất lượng thực tế.

Không thấy một lời gọi trong một thân hàm không chứng minh không có đường
lưu cùng trạng thái ở vị trí khác.

Đường ghi slider được nối bằng **cạnh gọi trực tiếp**, vượt qua mức chỉ thấy
nhãn/selector:

| Mẫu | `TDSlider.change` | Cạnh gọi helper | Helper / byte span |
|---|---|---|---|
| primary | `0x2419920` | `0x241997c → 0x243c0bc` | `0x243c0bc` / 4.256 |
| A | `0x24995c0` | `0x249961c → 0x241a394` | `0x241a394` / 2.228 |

Cả hai method lấy `key`, lấy `slider.value`, gọi helper rồi `updateCaption`.
Helper có các nhánh dùng `setBool:forKey:`, `setInteger:forKey:` và
`setDouble:forKey:`; một số nhánh gọi `postNotificationName:object:` với
literal `TDFeatureStateDidChange`. Không khẳng định mọi nhánh đều phát
notification, cũng chưa xác minh toàn bộ ràng buộc/default/migration của key.

`TDRow.pressed` (primary `0x2418d70`, A `0x2498a10`, đều 124 byte) lấy
`action` rồi có lời gọi gián tiếp: row là nơi phát action, không đủ bằng chứng
để coi mọi row là cùng một thao tác ghi bool.

**Suy luận để thiết kế menu mới:** control phát event có kiểu → state store
kiểm hợp lệ/lưu → notification hoặc callback UI → adapter do app sở hữu
tiêu thụ. Tên key không cung cấp implementation của feature adapter.

## 3. Picker và catalog là dữ liệu thay đổi theo thời điểm

`openPicker:key:title:` ở primary `0x2427808` và A `0x24a29f4` đều 320 byte:
đóng picker cũ, thiết lập `choiceKey`, `choices`, `filtered`, `pickerKind`, rồi
gọi `buildPickerWithTitle:remote:`. Method dựng picker ở `0x242b9ac` /
`0x24a6098` có table/search, data source/delegate, accessibility modal và
entry refresh catalog. `layoutPicker` là method riêng, đều 920 byte.

`searchBar:textDidChange:` ở `0x24293a4` / `0x24a4448`, đều 460 byte, dùng
`filteredArrayUsingPredicate:` rồi `reloadData`. `tableView:didSelectRowAtIndexPath:`
ở `0x2428f30` / `0x24a411c` có các nhánh `choiceKey`, typed conversion,
`setObject:forKey:`, dựng lại trang và `skinChoiceHandler`. Callback chưa được
resolve đầy đủ; không gọi mọi lựa chọn là ghi cùng một kiểu hoặc cùng key.

`TDRemoteCatalogStore` được đọc thêm ở ba entry:

| Entry | primary | A | Bằng chứng |
|---|---|---|---|
| `init` | `0x242d46c` / 1.168 | `0x24a8e18` / 1.168 | Nạp dictionary local; catalog/icons/ETag; URLSession ephemeral, tắt cache/cookie |
| `publish` | `0x242eb78` / 84 | `0x24aa524` / 84 | Dispatch `defaultCenter` và `postNotificationName:object:` |
| `refresh:` | `0x242ef98` / 336 | `0x24aa944` / 336 | fetch/forced/phase/successes/errors, systemUptime, startRequest và publish |

Controller nhận `remoteCatalogChanged:` (`0x2427c10` / `0x24a2dfc`, đều
408 byte), cập nhật choices/search và có nhánh build page. Do đó snapshot
chuỗi trong file chưa xác nhận danh sách lựa chọn hiện tại, thời điểm nhận
catalog hoặc payload máy chủ. Không truy vấn endpoint trong nghiên cứu này.

## 4. Ảnh trong cell có lifecycle, hủy công việc và revision

- `TDChoiceCell.setRemoteIcon:` ở `0x241a7a4` / `0x2499ec0`, đều 584 byte:
  hủy subscription cũ, thay representedURL/ảnh placeholder, gọi cache load.
- `prepareForReuse` ở `0x241aab8` / `0x249a1d4`, đều 204 byte: gọi superclass,
  hủy subscription, xóa subscription/representedURL và ảnh cell.
- `TDImageCache.init` ở `0x2415720` / `0x24953c0`, đều 984 byte: giới hạn
  cache, work/decode queue, operation concurrency, ephemeral URLSession,
  timeout/connection policy và observer. Chưa giải mọi giá trị số policy.
- `useRevision:` ở `0x2416808` / `0x24964a8`, đều 652 byte: đổi revision,
  clear cache/failedAt, duyệt pending và clear waiting.
- `load:completion:` tạo subscription rồi `enqueue:subscription:`; `finish:image:`
  đọc obsolete/revision, cập nhật cache/failedAt, giải phóng body/task và gọi
  completeCallbacks. Các entry enqueue/catalogChanged/deliver/finish có cạnh
  `_dispatch_async` được resolve qua stub.

**Suy luận:** thiết kế menu tương tự cần nhận dạng request/revision và hủy
khi tái sử dụng cell, để tránh ảnh cũ hoàn thành sau và gắn vào lựa chọn mới.
Đợt này chưa chứng minh mọi block completion, khóa đồng bộ, giới hạn đồng
thời hoặc thứ tự callback trên thiết bị; không gọi pipeline là race-free.

## 5. B: Metal/ImGui là một đường renderer khác

| Method | Start / byte span | Code đã quan sát |
|---|---|---|
| `ImGuiDrawView.initWithNibName:bundle:` | `0x2eb6b00` / 832 | `_MTLCreateSystemDefaultDevice`, `newCommandQueue`, helper C/C++ và dispatch async |
| `loadView` | `0x2ec1aec` / 676 | Lấy windows/root view/frame, tạo view và setView; chưa chứng minh scene selection phù hợp mọi app |
| `viewDidLoad` | `0x2ec1d90` / 704 | device, MTKView delegate/FPS/clear color, rồi loadSettings |
| `drawInMTKView:` | `0x2ec2078` / 125.972 | Cửa sổ đầu 65.536 byte có commandQueue/commandBuffer, render pass descriptor/encoder và nhiều helper/UI/state calls |
| `mtkView:drawableSizeWillChange:` | `0x2eea9a8` / 4 | Thân là một lệnh; không suy diễn toàn bộ đường cập nhật kích thước từ callback này |
| `loadSettings` | `0x2eeac20` / 14.628 | NSUserDefaults: bool/float/integer/string/object getter |
| `saveSettings` | `0x2eee544` / 14.800 | NSUserDefaults: bool/float/integer/object setter |
| `MetalContext.init` | `0x2f4c514` / 292 | Tạo buffer cache và pipeline-state cache |
| `dequeueReusableBufferOfLength:device:` | `0x2f4c638` / 1.332 | Duyệt cache, xét length/reuse time, tạo buffer nếu cần |
| `renderPipelineStateForFramebufferDescriptor:device:` | `0x2f4cb6c` / 3.632 | Function/library/pipeline descriptor, vertex layout, attachment formats và blend state |

Không coi body 125.972 byte là một widget độc lập. Chỉ cửa sổ đầu 65.536 byte
đã quét; endEncoding/present/commit và toàn bộ đường C++/provider chưa được
xác minh bởi cửa sổ này. Metadata chọn lọc cũng không cung cấp toàn bộ widget
ImGui vì phần đó có thể nằm trong helper C++ không có selector Objective-C.

`MERMenuSettings85` ở primary và B có `controls`, `changed:`, `saveNow`,
`bind`. `changed:` ở `0x24d2fa0` / `0x2f95be0`, đều 628 byte, đọc dictionary
`MER.EightHeroes438.Settings`, lấy `isOn` hoặc `selectedSegmentIndex`, tạo
giá trị typed rồi ghi lại bằng `setObject:forKey:`. `bind` ở `0x24d3864` /
`0x2f96484`, đều 2.100 byte, có restore giá trị, target-action và
sendActionsForControlEvents. Không tìm thấy lớp này trong classlist A đã
đọc; không suy ra A không có một provider khác.

## 6. Phần có thể khái quát và phần chưa thể mang nguyên sang app khác

Khái quát có căn cứ ở mức thiết kế: host lifecycle, layout/inset/keyboard,
state store có kiểu, target-action, data provider, picker filtering, image
subscription/cancellation và renderer adapter. So sánh 35 method cùng tên
giữa primary/A có 17 shape lệnh trùng sau khi bỏ immediate. Đây chỉ là
heuristic tìm họ mã; không chứng minh tương đương hành vi/ABI/dữ liệu.

**Tách binary nguyên trạng** chỉ là sao chép member đã xác định và kiểm hash.
Nó giữ nguyên code/data/dependency của cả member; không tự tạo một thư viện
menu độc lập. **Tách chức năng thành standalone** còn cần chứng minh tập
closure của code, class/category, ivar, symbol/fixup, dữ liệu, resource,
block callback, provider, state consumer và vòng đời host. Chưa có bằng
chứng closure đó trong đợt này.

Những framework trong các mẫu mang cùng binary nhiều nhóm code; tên AWS
không xác nhận đó là một SDK AWS thuần. Việc nhận được metadata hoặc sao
chép method bytes chưa tạo source có thể build, chưa đáp ứng relocation,
ObjC registration, dependency hoặc code signing của một app khác.

Với app có source và quyền tích hợp, phương án có thể kiểm thử được là menu
mới theo cùng nguyên lý, với action/provider do app định nghĩa. Kết quả
nghiên cứu ba mẫu này không cung cấp cách chèn binary phổ quát cho mọi IPA,
không khôi phục đầy đủ source, và không xác nhận tính năng game hoạt động.

## Phần còn unresolved

1. Chưa có runtime iOS mới, kiểm rotation/multi-scene/background hoặc từng control.
2. Chưa có CFG và closure đầy đủ của block/virtual-call/C++ provider.
3. Chưa đọc toàn bộ draw body B hoặc chứng minh cuối pipeline render.
4. Chưa có payload/catalog runtime, snapshot selection đầy đủ hay mọi default/migration.
5. Chưa chứng minh module menu cũ có thể build/chạy standalone trong host khác.

Đọc tiếp `menu-guide-vi.md` cho danh mục lịch sử và `variant-analysis.md` cho
quy tắc nhận dạng mẫu. Mọi địa chỉ trong tài liệu này chỉ áp dụng đúng hash
binary ở bảng đầu, là địa chỉ VM chưa cộng ASLR.
