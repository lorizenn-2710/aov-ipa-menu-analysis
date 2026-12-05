# Bóc tách yêu cầu, chứng cứ và tiêu chuẩn hoàn thành

Với phiên nhiều bước hoặc tiếp công việc đã lưu, dùng
[điều phối phiên](research-session.md) để chọn chế độ thực thi và khôi phục
checkpoint. Các mode của công cụ, nhãn evidence và acceptance ở đây vẫn giữ nguyên;
chế độ điều phối không phải tham số CLI mới của `review_case.py`.

## 1. Xác định kết quả người dùng đang yêu cầu

| Chế độ làm việc | Kết quả cần giao | Thay đổi được suy ra từ chế độ |
|---|---|---|
| `research` | Bản đồ thành phần, đối chiếu, bằng chứng và phần chưa biết | Báo cáo nghiên cứu; không tự sửa IPA |
| `diagnose` | Phân loại giai đoạn lỗi, kiểm giả thuyết và kết luận có căn cứ | Audit/báo cáo; sửa tool/code chỉ khi yêu cầu hiện tại có phạm vi đó |
| `rebuild` | IPA riêng và báo cáo tái tạo cho đúng nguồn được phép sửa | Tạo IPA theo yêu cầu/phạm vi hiện tại, không ghi đè nguồn |
| `skill_update` | Skill/code/tài liệu/prompt và gói chia sẻ đã kiểm | Cập nhật gói; không tự thay IPA hoặc thử thiết bị |

Đọc cả động từ và kết quả mong muốn. “Nghiên cứu sâu để nâng skill” là `skill_update`, dù prompt cũ trong gói nói tạo IPA. “Chỉ phân tích, chưa sửa” quyết định phạm vi đọc ngay cả khi đính kèm template rebuild. Có thể chia yêu cầu nhiều phần thành các chế độ liên tiếp, nhưng phải giữ riêng đầu ra và acceptance của từng phần.

Không hỏi lại thông tin đã có. Nếu còn thiếu, tiếp tục phần độc lập; chỉ hỏi khi thiếu dữ liệu làm thay đổi mục tiêu/target/quyền sửa hoặc kết luận cần thiết. Phân biệt ba trường hợp:

- Thiếu lựa chọn kỹ thuật nhỏ có thể giải quyết bằng test: tự khảo sát/test và quyết định.
- Thiếu log để chứng minh lỗi iOS: hoàn tất kiểm tĩnh, ghi rõ giả thuyết và dữ liệu tối thiểu còn thiếu; không tự bịa kết quả.
- Chưa rõ có được sửa IPA hay chỉ nghiên cứu: giữ IPA nguyên trạng và làm phần đọc trước khi hỏi ngắn gọn nếu còn cần.

## 2. Gắn mục tiêu với mẫu và lần kiểm

Ghi request mode, source SHA-256, component/slice, phạm vi được sửa và bằng chứng của lần làm việc hiện tại. Sử dụng quyền đã được cung cấp trong phiên đúng phạm vi đó; không buộc xác nhận lại chỉ vì đổi công cụ. Trùng hash chỉ xác nhận nội dung, không phải bằng chứng quyền hiện tại hoặc thử nghiệm thiết bị mới.

`package-validation.json` là tập kết quả có scope/run/revision, không phải chứng thực runtime chung. Validator chỉ kiểm tệp/inventory/hash, không chạy lại các assertion bên trong JSON. Các kết quả primary/v2/v3/v4 không được truyền sang A/B hoặc một lần ký/cài khác. Hash sau ký và hash binary đang cài chưa biết phải giữ `null`.

Trong inspector, `expected_binary_hash_matches` chỉ so với hash người gọi cung cấp. Trường cũ `historical_hash_scope_matches` được giữ như alias để tương thích, không chứng minh thuộc catalog primary; `case_reference_eligibility` vẫn là `not_assessed`. Xác định quyền dùng địa chỉ bằng manifest và binary thực tế riêng.

## 3. Phân rã theo lớp có ranh giới rõ

| Lớp | Câu hỏi cần trả lời | Sai lầm cần chặn |
|---|---|---|
| Yêu cầu | Muốn báo cáo, sửa tool, tạo IPA hay xác minh hành vi? | Tự đổi nghiên cứu thành tạo bản sửa |
| Danh tính | Đúng archive/hash/member/slice nào? | Dùng offset/hash hoặc kết quả cũ cho mẫu khác |
| Định dạng | ZIP/Mach-O/metadata nào đã đọc đủ? | Biến unsupported/unknown thành 0/false/list rỗng |
| Luồng code | Cần giữ thiết lập và continuation nào trong họ UI thực tế? | Buộc mọi họ phải có MenuLoad hoặc coi hình dạng lệnh là tương đương ngữ nghĩa |
| Thay đổi | Ít byte/file nào đủ giải quyết vấn đề đã xác minh? | Mở rộng sang SDK/hook khác vì gần nhau trong binary |
| Đóng gói/ký | Artifact, hash trang mã, profile và trust đã kiểm mức nào? | Coi CRC hoặc hash khớp là chữ ký/thiết bị chấp nhận |
| Hành vi | Menu, từng chức năng, game login và kết nối chạy ra sao? | Coi giao file hoặc user_report chung là test mọi chức năng |

Với họ native phù hợp, chuỗi primary là đầu mối. Với ImGui/Metal, Swift/C++ hoặc họ mới, chọn implementation/renderer và đường startup từ bằng chứng thực tế. Không thấy MenuLoad không có nghĩa là không có menu.

## 4. Vòng lặp giải quyết vấn đề

Với mỗi vấn đề có ý nghĩa, lưu ngắn: **quan sát → giả thuyết → phép kiểm có thể bác bỏ → kết quả → thay đổi tối thiểu → kiểm sau sửa**. Đây là bản ghi quyết định và bằng chứng có thể kiểm lại, không phải yêu cầu xuất suy nghĩ nội bộ dài dòng.

Ví dụ đã gặp: hai methodlist không đọc được từng bị coi là cùng danh sách rỗng. Phép kiểm dùng hai fixture code khác nhau nhưng metadata đều lỗi đã bác bỏ kết luận “metadata khớp”. Bản sửa giữ unknown và test hồi quy kiểm chính điều đó. Không sửa bằng cách đổi câu thông báo đơn thuần.

Khi có nhiều nguyên nhân khả dĩ, chọn phép kiểm phân biệt được chúng. Ví dụ: cài bị từ chối cần phân biệt archive, page hashes, profile/entitlement và trust; UI không hiện sau khi game đã chạy cần kiểm receiver/window/rootVC/main queue. Không thử vá timer hoặc xóa framework khi chưa phân biệt được nguyên nhân.

Tự xử lý các lỗi code/quy trình đã tái hiện trong phạm vi hiện tại. Với điểm chưa thể kiểm (thiết bị, trust, phản hồi máy chủ), ghi trạng thái và điều kiện đóng; không tiếp tục thêm patch suy đoán để làm mọi hàng thành xanh.

## 5. Acceptance matrix trước khi kết thúc

| Yêu cầu | Điều kiện chấp nhận | Bằng chứng | Trạng thái |
|---|---|---|---|
| Tạo IPA trước ký | File tồn tại, archive/hash/diff đúng, báo cáo đầy đủ | Tệp và phép kiểm của lần build | verified_static hoặc chưa đạt |
| Giữ IPA gốc | Không ghi vào nguồn, hash kiểm lại | Hash trước/sau hoặc kiểm tương ứng | verified_static/chưa kiểm |
| Menu mở | Quan sát trên đúng bản ký/cài và thiết bị | Log/quan sát hiện tại hoặc user_report được gắn scope | verified_runtime/user_reported/unverified |
| Giữ đăng nhập game | Thực hiện ca đăng nhập tương ứng | Bằng chứng thiết bị riêng | verified_runtime/user_reported/unverified |
| Giữ kết nối | Thực hiện ca mạng tương ứng | Bằng chứng thiết bị riêng | verified_runtime/user_reported/unverified |
| Nâng skill | File thay đổi đúng phạm vi, manifest, test, export dùng được | Kiểm gói và evaluation có run ID | verified_static/chưa đạt |

Cho từng mục thực tế một hàng riêng; không bắt người dùng thử phần họ không yêu cầu. Một artifact trước ký có thể hoàn tất yêu cầu giao artifact, trong khi hành vi iOS vẫn unverified. Nếu người dùng yêu cầu cả artifact và bảo đảm hành vi, phải báo rõ phần thứ hai chưa xác minh; một disclaimer không biến nó thành đã hoàn tất.

Các nhãn dùng trong review tool là `verified_static`, `partially_verified`, `unverified`, `failed`, `not_applicable`. `user_reported` và `verified_runtime` chỉ được agent ghi khi có bằng chứng mới tương ứng; review tool không tự nâng lịch sử sang các nhãn đó. Đủ test không chứng minh không còn lỗi.

## 6. Công cụ tổng hợp một case IPA

```sh
python3 scripts/review_case.py --ipa '/path/app.ipa' --mode research --output '/path/review.json'
python3 scripts/review_case.py --ipa '/path/app.ipa' --mode diagnose --ios-version '17.2' --install-log '/path/log.txt' --output '/path/diagnosis.json'
python3 scripts/review_case.py --ipa '/path/primary.ipa' --mode prepare_rebuild --expected-source-sha256 'HASH_64_HEX_THUC_TE' --output '/path/preparation.json'
```

`research` chạy discovery; hai mode còn lại thêm audit. Công cụ kiểm package, gắn cả hai report vào cùng source hash, kiểm nguồn không đổi giữa các bước, rồi xuất acceptance matrix, issue register và decision record ngắn. `prepare_rebuild` **chỉ kiểm đầu vào**; bước tạo IPA vẫn là lệnh riêng với yêu cầu và quyền hiện tại. Không có mode tạo IPA ngầm.

Output JSON được ghi hoàn chỉnh vào staging, flush/fsync rồi publish bằng hard link không ghi đè. Lỗi ghi/nén/serialize không để file JSON cuối cùng dở dang. Filesystem cần hỗ trợ hard link; nếu không, dùng thư mục local phù hợp thay vì tự hạ cơ chế chống ghi đè. Nếu cleanup bị từ chối, file `.partial` do công cụ tạo có thể còn lại. Cơ chế này không phải transaction cho cả IPA và nhiều báo cáo, cũng không hứa chống mọi tình huống mất điện.

`static_review_finished=true` chỉ nói việc review tĩnh đã xong. `ipa_created_by_this_tool=false`, trust và hành vi hiện tại chưa xác minh được giữ rõ. Source khác hash, app-root khác giữa discovery/audit hoặc nguồn thay đổi khi đang chạy thì từ chối ghép kết luận.

## 7. Tự đánh giá hành vi của skill

[workflow-evaluations.json](workflow-evaluations.json) chứa từng tình huống, kết quả quan sát, scope và trạng thái thực thi. Phân biệt test code tự động với forward-test agent và user_report; tình huống đề xuất chưa chạy không được ghi pass. Khi một case lộ lỗi, bổ sung test kiểm hành vi/invariant có ý nghĩa rồi sửa, không tạo test chỉ khớp lại câu chữ hướng dẫn.


## 8. Xuất cấu trúc và làm menu tùy chỉnh (v6)

Khi người dùng yêu cầu nghiên cứu/làm menu tổng quát, đi theo
[quy trình menu](menu-reconstruction-and-integration.md). Dùng exporter cho
member/class được chọn; dùng preparer cho schema/source mới. Đây là nhánh
workflow của agent, không phải giá trị --mode mới của review_case.py.

Không gộp các acceptance: metadata exported, control-to-consumer traced, source
generated, native compiled, code loaded, menu visible, adapter effect verified,
signed/installed. Preparer chỉ hoàn thành source generation và target assessment;
review_case vẫn chỉ hoàn thành static review. Tệp source có sẵn trong output
không chứng minh đã tích hợp vào IPA. Xem menu-v6-validation.json để lấy kết quả
của lần này, không nâng cờ thử iPhone historical sang kit mới.


## 9. Native build và IPA artifact v7

Build/link trên Linux với cross-toolchain/SDK là kết quả thật có compiler log,
khác compile-only scaffold v6. Embedder thêm dependency trong padding có sẵn
và tạo IPA riêng, có source pin/member comparison/audit. `COMPLETE.json` của
embedder chỉ là `complete_static_packaging`, không phải runtime acceptance.

Hai app demo link public class thật, kiểm được lỗi public visibility mà việc
chỉ compile dylib bỏ sót. Bản prototype cũ bị kiểm âm linker; artifact final
được kiểm độc lập sau rebuild. Khi đóng acceptance, giữ riêng các hàng: native
compile, native link, target archive, signatures/trust, device launch, bubble,
control/adapter/restore. Không nâng các hàng device nếu chưa có thiết bị hoặc
phản hồi/log mới. Xem menu-v7-validation.json và native-menu-demo.md.
