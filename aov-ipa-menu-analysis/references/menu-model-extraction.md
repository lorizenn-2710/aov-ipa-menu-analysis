# Xuất mô hình cấu trúc menu từ IPA

## Kết quả có thể tái sử dụng

`scripts/export_menu_model.py` bổ sung bước giữa discovery và nghiên cứu code:

```text
discovery → chọn member/slice/lớp → export metadata + fingerprint
          → lần UI/handler/state/consumer → thiết kế menu và adapter riêng
```

Công cụ đọc IPA tại chỗ, không giải nén ra thư mục, chạy app, sửa binary,
ký, upload hoặc tạo injector. Output JSON là mô hình bằng chứng; không phải
mã nguồn khôi phục, framework menu độc lập hay cấu hình menu đã chạy được.

Điểm mới so với inspector cũ là chọn được lớp bất kỳ bằng tên/prefix tường
minh và đọc thêm type encoding, superclass cục bộ, property, ivar và category
có đích được giải chắc từ metadata cục bộ. Vì vậy không bị giới hạn vào tên
framework, `TDMenuController` hay ba IPA mẫu.

## Cách chạy

Chạy discovery trước để tìm đúng member. Từ gốc dự án:

```sh
python3 -B aov-ipa-menu-analysis/scripts/export_menu_model.py \
  --ipa '/path/input.ipa' \
  --member 'Payload/Example.app/Frameworks/ExampleUI.framework/ExampleUI' \
  --class-prefix TD --class MenuLoad --class MERMenuSettings85 \
  --output '/path/new-menu-model.json'
```

Khi không truyền bộ chọn lớp, mặc định lấy prefix literal `Menu`, `TD`,
`MERMenu` và hai tên `ImGuiDrawView`, `MetalContext`. Khi truyền `--class`
hoặc `--class-prefix`, bộ chọn tường minh thay thế toàn bộ mặc định. Các cờ
lặp được; prefix không chạy regex. Ví dụ UI họ mới dùng `--class OtherPanel`
hoặc `--class-prefix ACME`. Nên chọn đủ các lớp state/view/cache/provider
liên quan sau discovery thay vì chỉ chọn controller chính.

`--member` là bắt buộc. Công cụ không tự mặc định AWSCognito hoặc suy rằng
không tìm thấy lớp được chọn có nghĩa toàn IPA không có menu. Output phải
chưa tồn tại; publisher ghi JSON hoàn chỉnh rồi publish độc quyền bằng hard
link. Exit 0 là đã xuất báo cáo, kể cả slice/metadata `partial` hoặc
`unsupported`; exit 2 là không thể hoàn thành xuất báo cáo.

## Cấu trúc bằng chứng

| Phần JSON | Cách đọc |
|---|---|
| `source`, `binary_sha256`, hash từng slice | Gắn kết quả với đúng archive/member/slice; file offset đã gồm offset fat slice |
| `resolved_class_inventory` | Danh tính của mọi class resolve được, kể cả chưa được chọn; dùng để chọn tiếp UI họ mới bằng tên/prefix thực tế |
| `classes[].superclass` | Chỉ hiện tên khi resolve được class metadata cục bộ; external superclass vẫn unresolved |
| `instance_methods`, `class_methods` | Selector, type encoding đã kiểm cú pháp, địa chỉ implementation và vị trí metadata |
| `properties` | Tên, type encoding và các attribute cấu trúc như readonly/nonatomic/ivar/getter/setter; không đọc giá trị property runtime |
| `ivars` | Tên, type, offset được metadata chỉ tới, size và alignment khai báo; không dump nội dung bộ nhớ |
| `categories.entries` | Category mà class đích khớp pointer đã resolve trong class list và thuộc bộ chọn |
| `categories.unresolved` | Không ghép tên category với class theo suy đoán; external bind/fixup chưa giải được giữ nguyên trạng thái |
| `methods[].code_interval` | Tóm tắt hash/khoảng giữa hai function start liền nhau nếu implementation bắt đầu đúng tại function start và toàn khoảng nằm trong một instruction section |
| `unique_code_intervals` | Các khoảng mã duy nhất, gồm danh sách ứng viên nhánh trực tiếp; method tham chiếu bằng `code_interval_key`, tránh nhân bản danh sách nhánh qua alias |

Type encoding thiếu/hỏng không làm biến mất selector. Các trường chưa đọc
được giữ `null`, trạng thái và lý do; không biến thành danh sách rỗng để báo
"khớp". Property/ivar cũng chỉ chứng minh cấu trúc khai báo, không chứng minh
default, min/max slider, khóa persistence, cách dùng giá trị hoặc chức năng game.
Superclass pointer bằng 0 chỉ được gọi root khi class_ro có cờ `RO_ROOT`;
nếu không, giữ `zero_pointer_unresolved` vì đó có thể là external bind slot.

Khoảng giữa hai `LC_FUNCTION_STARTS` **không** được gọi là kích thước hàm đã
chứng minh: có thể có padding, tail-call, chia thân hàm hoặc code/data xen kẽ.
Hàm cuối, entry không nằm trong function starts, dữ liệu function starts
unsupported hoặc active encryption marker không được bù bằng việc đọc cố
định 256/1024 byte. Các trường này giữ unverified.

Ứng viên `B`/`BL` chỉ được giải cho ARM64 little-endian căn lệnh hợp lệ; loại
vùng `LC_DATA_IN_CODE` khai báo. Đây là phép nhận opcode tuyến tính, **không**
phải call graph/CFG hoàn chỉnh. Dữ liệu chưa được khai báo trong instruction
section vẫn có thể tạo false positive. Chưa xác minh reachability, nhánh gián
tiếp, objc_msgSend receiver/selector, import stub, block callback hay trạng thái
heap/global. Không nâng một cạnh lexical thành luồng thực thi.

## Kiểm trên ba mẫu thật

Lần kiểm CLI ngày 2026-12-01, dùng bộ chọn mặc định, ghi report vào `/tmp`
và kiểm SHA nguồn trước/sau trong exporter:

| Mẫu | Member framework | Lớp chọn | Phương thức | Property | Ivar | Type method đọc được | Khoảng mã fingerprint được |
|---|---|---:|---:|---:|---:|---:|---:|
| primary `66c72737…` | AWSCognito | 18 | 417 | 138 | 131 | 417 | 417 |
| A `06a3aa10…` | AWSCognito | 15 | 381 | 130 | 123 | 381 | 381 |
| B `5c311bf2…` | AWSS3 | 3 | 62 | 18 | 14 | 62 | 62 |

Đây là số lượng metadata trong phạm vi bộ chọn, không phải số tính năng độc
lập hoặc số hàm đã hiểu ngữ nghĩa. Tất cả slice này giữ `partial` do lần lượt
7/6/6 category có class đích không resolve được từ pointer cục bộ. Không gọi
chúng là "không có category". Primary/A bổ sung TDRow, TDSlider, các lớp ảnh,
cache/catalog và view liên quan để nghiên cứu ngoài controller trung tâm;
B cho thấy biên ObjC của ImGui/Metal và state, chưa dựng lại phần C++ renderer.

Các báo cáo mẫu không tự nằm trong gói skill; parent workflow phải lưu báo
cáo mới cùng SHA-256 nếu cần bằng chứng lâu dài. Hai tệp A trùng nội dung vẫn
chỉ là một mẫu unique; không đếm thành kiểm chứng độc lập.

## Dùng mô hình để làm menu khác

1. Đọc class/property/method để chia controller, view, state store, adapter,
   cache/provider và lifecycle. Việc một lớp có superclass UIKit chưa đủ để
   suy ra layout hay khả năng chạy độc lập.
2. Đối chiếu selector với handler, notification, khóa cấu hình và consumer
   thực sự; ghi riêng điểm đã giải được và điểm chưa có bằng chứng.
3. Tạo schema menu mới từ yêu cầu của app đích: tab, control, ID, type,
   default/range/choice cùng callback có API riêng. Không sinh default hoặc
   chức năng gameplay từ tên `Aim`, `Skin` hoặc khóa preference.
4. Dùng implementation nguyên gốc của menu kit, rồi nối callback vào API
   của app có source/quyền sửa. Lớp chỉ dựng UI và ghi state không thay thế
   implementation consumer. Model exporter không chuyển machine code thành
   source hoặc tự tạo adapter dùng được cho mọi IPA.
5. Kiểm build/link/lifecycle/signing bằng toolchain iOS, sau đó mới kiểm
   thiết bị. Metadata/hash đúng không chứng minh menu đã được load hoặc xuất hiện.

## Giới hạn định dạng và ngân sách

- Dùng parser Mach-O 64-bit/fat và giới hạn ZIP hiện có: nguồn 4 GiB, member
  512 MiB, toàn archive giải nén khai báo 2 GiB, 20.000 entry, tối đa 16 slice.
- Mỗi slice tối đa 4.096 class/category pointer, 2.048 method/field mỗi list,
  tổng 32.768 method, 32.768 field, 32.768 cạnh nhánh, 2.048 cạnh mỗi interval.
  Mỗi khoảng mã tối đa 1 MiB. Trạng thái cắt nhánh được ghi rõ.
- Chỉ member được chọn và Info.plist cần thiết được đọc có CRC kiểm bởi ZIP
  reader. Công cụ này không thay thế kiểm CRC toàn archive của discovery/audit.
- Chỉ layout ObjC raw canonical đã hỗ trợ: không giải external bind,
  chained fixups, PAC, shared-cache pointer, compact/optimized layout mới hoặc
  Swift/C++/IL2CPP nói chung. Không gỡ bit cao để đoán địa chỉ.
- Category đọc prefix sáu pointer, chưa đọc protocol list hoặc class-property
  extension; property/ivar đang xuất là metadata instance. Không diễn giải
  unsupported thành không có chức năng.
- Không xuất byte mã máy, chuỗi tùy ý, URL ngoài, license/key/token,
  provisioning identity hoặc clipboard.

Định nghĩa layout để đối chiếu (nguồn chính thức, truy cập 2026-12-01):
[Apple objc4 runtime](https://github.com/apple-oss-distributions/objc4/blob/main/runtime/objc-runtime-new.h),
[Apple dyld chained fixups](https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/fixup-chains.h).
Các nhánh `main` có thể đổi; khi thêm layout mới phải đối chiếu revision và
fixture tương ứng thay vì xem layout hiện tại là bất biến.

Kiểm hồi quy bằng dữ liệu tổng hợp, không thực thi instruction:

```sh
cd aov-ipa-menu-analysis/scripts
python3 -B -m unittest test_menu_model -v
```

Các ca kiểm absolute/relative/indirect-selector method, type lồng nhau,
superclass/property/ivar, category chưa giải, signed branch immediate,
data-in-code, thiếu cận hàm, encryption marker, ngân sách, mixed-fat,
nguồn đổi giữa chừng và không ghi đè report.
