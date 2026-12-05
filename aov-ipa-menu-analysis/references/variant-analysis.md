# Phân tích và tiếp nhận nhiều biến thể IPA

## Khả năng áp dụng thực tế

Bản 3 mở rộng **khảo sát và đối chiếu**, còn script tái tạo giữ nguyên phạm vi primary. Có thể đưa một IPA mới vào công cụ để tìm thành phần và bằng chứng; chưa có bộ sửa tự động cho mọi loại menu. Không tạo patch A/B trong đợt nghiên cứu này.

| Trường hợp | Có thể tự kiểm tra | Điều vẫn phải xác minh |
|---|---|---|
| IPA primary đúng hash | Toàn nguồn, binary, địa chỉ/opcode; dùng rebuilder nếu được yêu cầu sửa | Ký lại và runtime cho lần cài cụ thể |
| Binary nguyên trạng nhưng member đổi tên | SHA-256 nhận dạng không phụ thuộc basename | Dependency/đường dẫn tải và toàn archive; rebuilder primary vẫn từ chối archive khác |
| Binary khác hash, section `__text` bằng nhau | Nội dung section mã được băm bằng nhau trên đúng CPU/subtype | VM, load command, dữ liệu/ObjC, fixup và chữ ký; chưa thể nói “chỉ đổi chữ ký” |
| A/native UI gần primary | Tìm MenuLoad/TDMenuController; so selector và dấu vân tay | Đường thiết lập, continuation và điều kiện UI mới; không dùng offset primary |
| B/ImGui Metal | Tìm tổ hợp ImGuiDrawView/MetalContext và UI trạng thái trong AWSS3 | Chuỗi auth→renderer chưa được chứng minh đầy đủ |
| Họ mới hoặc không thấy lớp quen | Kiểm archive/header/slice và ghi phần đã đọc được | Mã C++/Swift, stripped, category-only, pointer encoded hoặc logic khác có thể nằm ngoài bộ chọn |

## Quy trình dùng công cụ

Từ thư mục skill, kiểm manifest rồi tạo discovery JSON mới:

```sh
python3 scripts/validate_package.py
python3 scripts/analyze_variants.py --ipa '/path/reference.ipa' --output '/path/reference-discovery.json'
python3 scripts/analyze_variants.py --ipa '/path/new.ipa' --compare '/path/reference-discovery.json' --output '/path/new-discovery.json'
```

Nếu có nhiều app cấp Payload, chọn rõ `--app-root 'Payload/Example.app'`. Công cụ không tự mở ZIP lồng; app snapshot trong ZIP không được coi là app ngoài đang thực thi.

Discovery đọc magic của các member trong app đã chọn, không dựa tên AWSCognito/AWSS3. Nó kiểm SHA nguồn, CRC, plist và đường dẫn trùng, rồi quét mọi Mach-O trong ngân sách. Mỗi slice được báo riêng; slice 32-bit chưa hỗ trợ vẫn hiện `unsupported`, không biến mất. Component thuộc PlugIns được ghi scope extension.

Ba mức đối chiếu được giữ riêng:

1. `exact_binary_sha256`: nội dung binary khớp theo hash trong báo cáo. Khi dùng report từ nơi khác, phải kiểm lại hash artifact tham chiếu; câu lệnh compare không tự mở lại artifact đó.
2. `matching_code_sections`: các section `__text` khớp bytes/hash và cùng CPU/subtype. Không kết luận toàn binary hay mọi dữ liệu giống nhau.
3. `matching_selected_metadata` / `shared_metadata_roles`: gợi ý các lớp/selector có vai trò tương ứng; có thể nhiều-nhiều. Không gọi đó là chứng minh tương đương hành vi.

Không phát sinh điểm số “tương thích 95%” từ vài chuỗi. `primary_rebuilder_supported_input` chỉ true khi **nguồn và member/binary** đúng primary. Các mức khác cần phân tích code và phạm vi sửa hiện tại; không có chế độ tắt kiểm hash để chạy rebuilder lên họ mới.

`candidate_members` là các component có dấu vết metadata phù hợp để đọc tiếp, không phải danh sách component chắc chắn thực thi menu. Mở báo cáo, chọn slice/role, rồi dùng inspector với `--member` cụ thể. Một lớp như MERMenuSettings85 hoặc số phương thức ASStatusView không đủ phân loại riêng: chúng xuất hiện ở nhiều họ.

## Kết quả trên mẫu có sẵn

Đã quét ba IPA duy nhất: primary và A có 26 Mach-O mỗi mẫu; B có 28. Discovery chọn AWSCognito ở primary/A và AWSS3 ở B. Hai tệp A trùng hash nên không tính là hai biến thể độc lập.

Nghiên cứu code cho thấy A đổi `initTapGes` thành `install`. Hai thân UI đều 832 byte/208 lệnh và có cùng hình dạng mnemonic/register sau khi bỏ immediate; đây chỉ là heuristic tìm họ. Gate A dài 48 byte thay vì 36 và có bước `UTF8String` trước setter, chứng minh rằng giống họ UI không đủ để sao chép cách gọi hoặc vị trí sửa.

Các hash, địa chỉ, giới hạn và đối chiếu mới nằm trong [variant-research.json](variant-research.json). Chưa tạo IPA sửa cho A/B; chưa có kiểm thử iOS mới trong đợt này. Báo cáo dùng ổn trên iPhone trước đó chỉ gắn với bản primary mà người dùng đã nhận.

## Phần chưa hỗ trợ và kiểm tra hồi quy

Khi tiếp nhận một nguồn mới, giữ discovery JSON gắn SHA nguồn/binary và app-root. Nếu cần đưa vào kiến thức lâu dài, thêm bản ghi riêng trong `additional_sources` với sample ID mới, thành phần/hash và bằng chứng đã đọc; không thay `primary_source` hoặc danh tính A/B. Thêm tên lớp vào bộ chọn chỉ khi có mẫu thực và test chứng minh lợi ích, không suy từ tên framework. Mọi quy trình tạo bản sửa mới phải có bằng chứng code/ABI/UI và kiểm archive riêng; chỉ sau đó mới có thể bổ sung script giới hạn theo đúng hash. Quyền sửa và phản hồi runtime phải ghi theo từng nguồn.

- Không đọc giá trị token, khóa ký hoặc dữ liệu mạng; chỉ xuất tên lớp/selector chọn lọc, địa chỉ và hash.
- Chưa giải chained fixup/PAC, shared-cache pointer hoặc toàn bộ metadata Swift/C++; không tự gỡ bit cao để đoán con trỏ. Cảnh báo `unresolved` phải được giữ.
- Slice có `cryptid != 0` vẫn có thể kiểm hash byte lưu trên đĩa nhưng không được dùng làm bằng chứng mã rõ giống nhau. `cryptid=0` cũng không loại trừ bảo vệ tùy chỉnh; discovery không giải mã code.
- Header/metadata được giữ ngay cả khi function-start không đọc được. Trường chưa đọc là `null/not_parsed/unsupported`, không phải false/0.
- Ngân sách mặc định: archive 20.000 mục/2 GiB giải nén, member 512 MiB, tổng Mach-O đọc 1,5 GiB, 128 component và 50.000 cặp slice so sánh. Vượt hạn mức thì ghi lỗi, không tự tăng.
- `--compare` nhận JSON schema hợp lệ trong giới hạn 16 MiB. Lỗi plist/XML, multi-app chưa chọn, report sai cấu trúc và đường dẫn archive không an toàn trả lỗi JSON; không chạy nội dung.

Chạy bộ kiểm tra nhỏ bằng `python3 scripts/test_variant_analysis.py -v`. Fixture chỉ là dữ liệu tổng hợp; không thực thi mã. Nó kiểm đổi tên member, code giống nhưng binary khác, metadata rỗng, vai trò renderer, mixed-fat, function-start lỗi, multi-app, report lỗi, ngân sách và không xuất chuỗi tùy ý. Đối chiếu thật primary/A/B và kiểm độc lập được lưu riêng trong bằng chứng.

## Căn cứ định dạng và ABI

Apple quy định SP ARM64 căn 16 byte; đây là một điều kiện để review lời gọi, không thay thế kiểm trạng thái và UI. Nguồn: [Writing ARM64 code for Apple platforms](https://developer.apple.com/documentation/xcode/writing-arm64-code-for-apple-platforms), truy cập 2026-11-30.

Định nghĩa dyld phân biệt nhiều pointer format, gồm các biến thể arm64e có thông tin xác thực. Vì vậy parser hiện tại giữ giới hạn chưa giải fixup, thay vì coi mọi giá trị trên đĩa là địa chỉ VM trực tiếp. Nguồn: [Apple dyld fixup-chains.h](https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/fixup-chains.h), truy cập 2026-11-30.

objc4 mô tả nhiều dạng method metadata, gồm relative offset và pointer/signed pointer. Đó là lý do cần giữ ngữ cảnh slice/layout và báo unsupported cho biểu diễn chưa giải được. Nguồn: [Apple objc4 objc-runtime-new.h](https://github.com/apple-oss-distributions/objc4/blob/main/runtime/objc-runtime-new.h), truy cập 2026-11-30. Các URL main có thể đổi; khi triển khai hỗ trợ định dạng mới cần kiểm revision đang dùng.
