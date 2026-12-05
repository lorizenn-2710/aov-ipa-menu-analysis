# Menu tùy chỉnh và nghiên cứu dựng lại menu gốc

## Hai đầu ra cần phân biệt

V8 có renderer UIKit và feature registry bằng mã mới. Bộ functional có 12
handler có implementation; bộ custom có bốn ID khác, dùng cùng loader. Đây là
kiến trúc để viết chức năng của app/module, không phải cơ chế tự tạo tính năng
chỉ từ tên nút hoặc tự có quyền/API mà app không được cấp.

Nhánh original UI study dùng catalog đúng hash và số liệu layout từ mã primary.
Nó dựng lại cấu trúc để đối chiếu, chưa phục hồi nguyên bộ source hoặc chức
năng game. Các control gốc chưa có consumer được disable rõ, không giả là đã
hoạt động. Functional demo và UI study là hai app riêng.

## Thêm một chức năng mới

1. Chọn ID ổn định, kiểu input và effect/API có thật. Đổi nhãn không đổi ID.
2. Đăng ký block trong factory `NMKCreateFeatureRegistry` của source riêng.
3. Khai báo cùng ID/type trong `features.json`; thêm control vào `menu.json`.
4. Build với `--features-source` và `--features-manifest`. Loader không cần sửa.
5. Thử callback accept/reject, restore, uninstall và effect thực tế trên iOS.

Ví dụ source factory cho một label của module:

```objc
#import "NMKFeatureRegistry.h"
NMKFeatureRegistry *NMKCreateFeatureRegistry(NMKFeatureContext *context, NSError **error) {
    NMKFeatureRegistry *registry = [[NMKFeatureRegistry alloc] initWithContext:context];
    UILabel *label = [[UILabel alloc] initWithFrame:CGRectMake(20, 80, 280, 50)];
    label.textColor = UIColor.systemBlueColor;
    if (![context attachOwnedView:label error:error]) return nil;
    BOOL registered = [registry registerIdentifier:@"app.greeting" type:@"text"
        handler:^BOOL(NMKFeatureContext *c, id value, NSError **e) {
            (void)c; (void)e;
            label.text = value; // Registry checks the typed value before calling.
            return YES;
        } error:error];
    return registered ? registry : nil;
}
```

Manifest tương ứng:

```json
{"schema_version":1,"features":[{"id":"app.greeting","type":"text"}]}
```

Control cần `id: app.greeting`, `type: text`, `default` và `max_length`. Tham khảo
`NMKCustomFeatures.example.m` cùng hai JSON custom: ví dụ hoàn chỉnh có text,
visibility, increment/reset counter và một control disabled không có adapter.

Kiểm điều kiện trước khi tạo side effect. `NO` giữ state/control của menu nhưng
không tự hoàn tác mọi thay đổi mà handler đã thực hiện trong app. Tác vụ dài
cần queue/completion của host; callback accepted không đồng nghĩa tác vụ async
đã hoàn tất. Với feature dùng framework/capability khác, build và host app phải
có dependency, entitlement/usage description phù hợp trước khi gọi API đó.

## Tùy chỉnh hình thức

JSON đổi tab, label, order, control, giá trị mặc định/range/options, enabled state
và appearance. Native source cho phép tạo renderer/control mới khi schema hiện
tại chưa đủ. Không dùng JSON làm script hoặc selector để thực thi.

| Phần | V8 hỗ trợ |
|---|---|
| Điều khiển | toggle, slider, searchable choice 2–256 option, action, text single-line |
| Appearance | system, compact-dark, primary-study; accent, font và bubble size |
| Panel | kéo header, clamp safe area, body scroll, sidebar trong dark styles |
| Phiên UI | giữ tab/offset khi đổi trang và đóng/mở; không hứa lưu tab qua cold launch |
| Input | text validation, keyboard inset, picker cancel/search, callback rollback UI |
| State | namespace riêng, restore hợp lệ; actions/disabled không replay |

`primary-study` dùng công thức responsive đã đọc từ primary và không cho override
panel width/height; các style khác cho chỉnh kích thước trong giới hạn schema.
Xem [renderer](native-menu-renderer-v8.md) để biết bounds và semantics chính xác.

## Lấy thành phần và đọc code trong IPA gốc

Các mức đã làm được:

- `export_menu_model.py`: lớp, selector/type, property/ivar/category giải được,
  fingerprint và địa chỉ method. Đây là cấu trúc, không phải thân source.
- `inspect_menu_layout.py --disassemble`: instruction ARM64 có địa chỉ,
  numeric/API argument candidates, boundary/hash và trạng thái chưa resolve.
- [Nghiên cứu layout](original-menu-layout-v8.md): 24 khoảng UI method, palette,
  geometry primary/A riêng, pseudocode diễn giải bằng tay và phần unknown.
- `create_menu_study.py --copy-component`: copy nguyên byte component được chọn
  để phân tích local, giữ cả code auth/non-menu. File copy không phải menu đã tách
  độc lập; không được đưa binary gốc vào gói skill chia sẻ.

Ví dụ tạo study từ đúng primary:

```sh
python3 scripts/create_menu_study.py \
  --ipa '/path/83e7b991-1ee4-4da6-a42a-64ed61f3bed0.ipa' \
  --member 'Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito' \
  --copy-component --output-dir '/path/new-original-ui-study'
```

Catalog cần đúng SHA component. Công cụ không chuyển địa chỉ primary sang IPA
khác hash. Mọi preview default/widget suy luận được ghi trong `menu-study.json`;
range chưa rõ không được bịa. Namespace study không đọc/ghi preference của game.

## Giống đến đâu?

Preset dùng panel width `min(landscape ? .76W : AW−16, AW−16,680)`, height
`min(.86AH,365)`, sidebar 80/86 và một số màu/radius đã resolve. Bảng so sánh
trong layout reference chỉ rõ phần đã thấy, phần do renderer mới chọn và phần
unknown. Font/hit target được làm lớn hơn trong kit; icon, accent toàn menu,
provider/catalog và mọi animation gốc chưa dựng lại hoàn chỉnh. Không gọi nó là
bản giống từng pixel hoặc source gốc được khôi phục.

Sau khi có ảnh/quan sát menu gốc ở cùng kích thước và orientation, đối chiếu
frame, màu, font, icon, spacing, picker và các trạng thái mở/đóng/kéo. Device test
mới cần gắn đúng artifact sau ký. Phản hồi v7 không tự xác nhận renderer/registry
v8 đã chạy đúng.

## Các artifact v8

Từ root dự án, các app đã được chuẩn bị trong:

- `artifacts/builds/native-menu-v8-demo-functional-final/`: 12 control có handler mẫu.
- `artifacts/builds/native-menu-v8-demo-custom-final/`: bộ ID/function riêng dùng loader cũ.
- `artifacts/builds/native-menu-v8-demo-original_ui-final/`: UI study năm tab theo catalog.

Mỗi bộ có Legacy và Scene, identity khác nhau để cài song song. Đây là **demo
nguyên gốc trước ký**, không phải bản game đã bỏ UID/key. Các compiler/link/archive
check nằm trong `demo-verification.json`; interaction iPhone v8 vẫn cần kiểm.

Xem [kiểm chứng v8](menu-v8-validation.json) để lấy hash/test/scope của lần chạy.
