# State, migration và consumer UI — nghiên cứu bổ sung bản 7

## Phạm vi và nguồn

Đợt này đọc code **nguyên trạng** primary/A để nối xa hơn nhãn menu: key →
API có kiểu → bộ nhớ → chuẩn hóa/migration → consumer UI đã xác định. Không
thay IPA, chạy app, gọi endpoint, vượt xác thực hoặc sửa code bảo vệ/game.

| Mẫu | IPA SHA-256 | Binary member | Binary SHA-256 |
|---|---|---|---|
| primary | `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac` | `Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito` | `d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2` |
| A | `06a3aa107a6ad81ad28d266f3c256797c2f877fafea05808ab99d22ae5ee998d` | Cùng member AWSCognito ở trên | `ace51eb29b4ebd4aba751cc2c39c19f55e23c72e44654a6d7690cdf0d76b611e` |

Cả hai slice ARM64 có file offset `0`. Mọi địa chỉ dưới đây là VM chưa cộng
ASLR và chỉ áp dụng đúng hash tương ứng. Nguồn đã kiểm SHA-256 trước/sau,
không đổi. Không dùng kết quả này để xác nhận binary đã ký lại hoặc đã cài.

`artifacts/reports/menu-state-consumers-v7.json` ngoài gói skill giữ tám key
primary, đối chiếu CameraHeight ở A, trace có kiểu và **19 cửa sổ lệnh** với
method/function boundary, hash byte và địa chỉ từng site. Báo cáo này là bằng
chứng tĩnh; không phải source hoặc một bộ vá.

## 1. Receiver cấu hình được nối tới nguồn khởi tạo

Cache chứa đối tượng cấu hình không được coi là NSUserDefaults chỉ từ tên key:

- primary: class-bind slot `0x2a45b30` mang symbol
  `_OBJC_CLASS_$_NSUserDefaults`; dispatch `standardUserDefaults` tại
  `0x24455f8`, giữ return object rồi store tại `0x2445608` vào global
  `0x2b8dbd8`.
- A: class-bind slot `0x260a378`; dispatch tại `0x241c4c4`, store tại
  `0x241c4d8` vào global `0x2720720`.

Các trace typed getter/setter bên dưới lần được receiver từ những global này.
Kết luận có điều kiện initializer đã chạy; chưa chứng minh thứ tự khởi tạo của
mọi đường thực thi hoặc việc global không bao giờ bị thay ở runtime.

Phương pháp bổ sung dùng fixed-point normal CFG: tại merge chỉ giữ giá trị
trùng trên mọi predecessor đã giải, bỏ volatile registers qua call chưa biết,
theo một số stack spill và quy ước return ARM64. Parser bind áp dụng phép cộng
offset unsigned 64-bit và kiểm địa chỉ phát sinh nằm trong segment; không
gỡ bit PAC/chained pointer để đoán địa chỉ. Đây vẫn là helper nghiên cứu hẹp,
chưa phải decompiler tổng quát, exception CFG hoặc chứng minh toàn chương trình.

## 2. Tám key có bằng chứng định lượng mới

| Key primary | API/state đã nối | Chuẩn hóa hoặc migration đã đọc | Consumer và giới hạn |
|---|---|---|---|
| `TDControlDefaultsVersion` | `integerForKey:` tại `0x243f82c`; ghi integer tại `0x243f8a4` | Giá trị `<= 0` chạy khối ghi ba default float liền kề rồi ghi version `1`; giá trị dương bỏ qua khối này | Guard migration, không phải version của mọi schema trong app |
| `TDAimDirectionDefaultApplied` | Đọc bool tại `0x243f8c0`; ghi bool tại `0x243f934` | Khi marker false **hoặc** `objectForKey(AimType)` không có: ghi `AimType = 3`, marker true | Không suy ra đây là reset mọi cấu hình hoặc giải thuật aim |
| `AimType` | Presence check `0x243f8e4`; ghi integer `3` tại `0x243f91c`; đọc integer ở `0x243e0ac`/`0x243ff40` | Đã nối store integer vào global `0x2b4a7b8`; chưa có complete enum/range | Đã hiểu default/memory; consumer thuật toán vẫn unknown |
| `RavenMenuFPS` | Đọc integer `0x243fd28`; state `0x2b4a824`, slot chuẩn hóa thứ hai `0x2b4a830` | Bootstrap chỉ nhận `{30,60,90,120}`, còn lại dùng `60` | UI segmented control được nối rõ; không chứng minh FPS toàn game |
| `TDAimVisible` | Đi qua dictionary default/missing-key và numeric-reader fallback | Dictionary dựng tại `0x243da70` có giá trị boxed từ byte runtime `0x2b8dd40`, chưa chứng minh default literal true/false | `refreshState` đọc key rồi dùng kết quả is-zero cho `aimBubble.setHidden:`; đây là hiển thị bubble |
| `TDCooldownStyle` | Getter/setter integer; memory `0x2b4a820` | Load: giá trị bằng `2` giữ `2`, còn lại thành `1`; đường write chỉ nhận đúng `1` hoặc `2`, giá trị khác bị bỏ | Khác nhau giữa phục hồi state hỏng và từ chối input mới |
| `TDFakeNameScope` | Getter/setter integer; memory `0x2b8dbe8` | Load: bằng `1` thành `1`, còn lại thành `0`; đường write chỉ nhận đúng `0` hoặc `1` | Không chứng minh tác động đổi tên trên server/game |
| `CameraHeight` | Bootstrap `floatForKey:` → float global `0x2b4a7b0`; writer generic dùng `setDouble:forKey:` | UI range `[0,5]`; load-state guard finite/positive rồi clamp tối đa `5`, còn lại `0`; writer chọn clamp `[0,5]` cho key này | Đã nối reader/UI/state và một số địa chỉ load khác; chưa giải consumer camera phía game |

Đây là tám key đã theo trong phạm vi mới, không phải tám chức năng được thử
trên thiết bị. Một số tên mô tả như `configuration_read_number` vẫn là alias
của người phân tích, không phải symbol nguồn đã khôi phục.

## 3. FPS: giá trị UI và callback renderer chưa đồng nghĩa nhau

`TDMenuController.fpsChanged:` tại `0x241f500` kiểm index `0..3`, đọc bảng
`int32[4]` **`[30,60,90,120]` tại `0x28ef994`**, gọi writer ở `0x241f540`,
rồi làm mới UI. `refreshState` gọi reader cho `RavenMenuFPS` ở `0x241ee4c`,
tìm index tương ứng rồi `fpsControl.setSelectedSegmentIndex:` tại `0x241eec4`.

Bootstrap `0x243fd28..0x243fdb0` kiểm cùng tập giá trị bằng bitmask và ca `30`,
fallback `60`. Nhánh writer cho key này cập nhật hai slot integer rồi dispatch
async tại `0x243cdbc`, với block literal `0x2a25d58`.

Block literal trỏ tới invoke **`0x2443d30`**. Trong invoke này:

1. Đọc receiver từ global `0x2b6f218`; nil thì không gọi tiếp.
2. Dispatch selector `displayLink` ở `0x2443d50`.
3. Đặt argument **`60`** tại `0x2443d68` rồi gọi
   **`setPreferredFramesPerSecond:` tại `0x2443d6c`**.

Đây là một callback có giá trị cố định `60`, không đọc trực tiếp lựa chọn UI
30/90/120. Metadata còn có `CooldownOverlayView.displayLink` và
`updateCooldownLayers`, nhưng class thực của object trong global receiver chưa
được resolve hoàn chỉnh, nên không ghép chúng thành runtime receiver theo tên.

Các slot FPS còn có địa chỉ đọc tĩnh ngoài controller đã liệt kê trong JSON.
Chưa giải toàn bộ đường đó. Vì vậy không gọi tùy chọn UI là đã áp giới hạn FPS
toàn game, và cũng không suy từ callback cố định này rằng mọi consumer đều bỏ
qua giá trị. Runtime và các consumer còn thiếu vẫn cần bằng chứng riêng.

## 4. Visibility và default theo dữ liệu

Trong `refreshState`, call tại `0x241ec38` đưa literal `TDAimVisible` vào
reader. Sau phép so sánh zero, lấy `aimBubble` tại `0x241ec54`, rồi
`setHidden:` tại `0x241ec70`. Đây là cạnh consumer UI cụ thể; không gán cho
nó ý nghĩa bật/tắt thuật toán aim.

Loader dựng dictionary gồm key này; giá trị được `numberWithBool:` tại
`0x243d950` từ byte runtime `0x2b8dd40`. Loop `0x243db28..0x243db98` đọc
`objectForKey:`, bỏ qua key đã có và chỉ lấy giá trị dictionary/ghi
`setObject:forKey:` khi key thiếu. Do đó không tự ghi default boolean cố định
cho `TDAimVisible` trong bảng menu mới hoặc coi bước này là `registerDefaults:`.

Nghiên cứu không xác nhận byte nguồn ở mọi thời điểm, lịch sử preference hoặc
giá trị thực tế trên iPhone. Phân biệt dictionary default có thể dựa state
runtime với một hằng literal là cần thiết khi tái dựng menu.

## 5. Typed write có nhánh từ chối và continuation riêng

`TDCooldownStyle`:

- Load `0x243d714` → so với `2` → store `1/2` tại `0x243d728` và ghi lại
  integer tại `0x243d73c`.
- Write helper `0x243c5e8..0x243c630` chỉ chấp nhận số đúng `1` hoặc `2`;
  số khác rẽ thẳng cleanup. Accepted value được store và ghi integer tại
  `0x243c62c`.

`TDFakeNameScope`:

- Load `0x243d754` → so với `1` → store `0/1` tại `0x243d764`, ghi lại tại
  `0x243d774`.
- Write helper `0x243c644..0x243c688` chỉ nhận đúng `0/1`, ghi integer tại
  `0x243c684`; không phải cứ chuyển số sang int là được chấp nhận.

Cả hai nhánh accepted này đi tới `0x243d084`, rồi `dispatch_async` ở
`0x243d0a0`, thay vì trực tiếp qua một site post `TDFeatureStateDidChange`
trong đường đã review. Helper tổng thể có các nhánh khác post notification;
không gán cùng notification/callback cho mọi key chỉ vì cùng gọi một helper.

## 6. CameraHeight: range UI, representation và memory consumer

Hai native sample cùng có method type encoding:

```text
@72@0:8@16@24f32f36{CGRect={CGPoint=dd}{CGSize=dd}}40
```

Đó là `slider:key:min:max:frame:` với min/max kiểu float. Call primary
`0x2423b74` có `s0=0`, `s1=5`; A tại `0x24a24a4` cũng có `0/5`.

Ở primary, `floatForKey:` tại `0x243fd0c` được store thẳng vào float global
`0x2b4a7b0` tại `0x243fd14`. Bootstrap sau đó gọi loader tại
`0x24400f8 → 0x243d564`. Cửa sổ loader `0x243e2fc..0x243e328` xử lý giá trị
không hữu hạn/không dương thành zero và giới hạn trên `5`. Writer cũng có
nhánh clamp `[0,5]` trước setter double chung. Không đồng nhất kiểu ghi
preference, kiểu bộ nhớ và độ chính xác slider.

Ở A, `doubleForKey:` tại `0x241ba50` được kiểm non-finite, clamp `[0,5]`,
chuyển float rồi trao đổi bit bằng `ldaxr/stlxr` tại
`0x241ba90/0x241ba94` vào `0x2720738`. Nếu giá trị đổi, đặt byte ở
`0x272073c`; giá trị hiệu lực chuyển lại double và ghi vào preference tại
`0x241badc`. Nhánh write `0x241a814..0x241a90c` có cách chuẩn hóa/trao đổi
float tương tự. Không suy từ atomic exchange này rằng toàn app không có race.

Primary reader nhận đúng key sẽ load global ở `0x243bd4c` và chuyển float
sang double cho UI. Còn các load tĩnh tại `0x243190c`, `0x24319bc`,
`0x243584c` là candidate consumer ngoài đường UI đã giải, thuộc function
start `0x24318c4`, `0x2431990`, `0x2435664`. Đợt này chỉ ghi địa chỉ load,
không phân tích/patch thân game hoặc xác nhận công thức camera, đơn vị,
hiệu quả trong trận. Những ngữ nghĩa đó giữ **unknown**.

## Cách áp dụng vào menu mới

Phần khái quát được là hợp đồng có kiểu và migration: phân biệt namespace/
schema version, missing-value default, chuẩn hóa state đọc từ đĩa, kiểm input
mới và consumer có callback riêng. Không sao chép các key, địa chỉ hoặc giả
định gameplay này vào NativeMenuKit. App tự phát triển cần state schema và
adapter của chính mình, cùng acceptance riêng cho persistence, UI và feature.

Các key không thấy dưới dạng literal trong `__cfstring` A không được coi là
không tồn tại trong toàn app. Không có runtime mới, complete use-def graph,
consumer game hoàn chỉnh hoặc source recovery trong đợt nghiên cứu này.
