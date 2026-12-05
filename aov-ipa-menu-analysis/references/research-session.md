# Điều phối phiên nghiên cứu và phát triển menu IPA

Đọc khi bắt đầu tác vụ nhiều bước, tiếp một case đã lưu hoặc bàn giao phiên.
Tài liệu này kết hợp cách chia chế độ, giao kết quả vào tệp và tiếp phiên của
bộ Gemini với quy trình bằng chứng của gói menu IPA. Không phụ thuộc đường dẫn
`~/.gemini`, thương hiệu, công cụ riêng hoặc cơ chế tự nạp của một ứng dụng.

## 1. Chọn chế độ theo kết quả người dùng yêu cầu

| Chế độ điều phối | Việc thực hiện | Điểm hoàn thành |
|---|---|---|
| Nghiên cứu/chẩn đoán | Đọc đầu vào, kiểm giả thuyết, ghi bằng chứng và giới hạn | Câu hỏi có kết luận được kiểm hoặc xác định chính xác dữ liệu còn thiếu |
| Xây dựng | Tạo source/config/artifact trong phạm vi yêu cầu | Đầu ra tồn tại và vượt kiểm tra tương ứng; runtime được ghi riêng |
| Lập kế hoạch | Ghi kế hoạch theo định dạng sẵn có của dự án | Có mục tiêu, phạm vi, bước làm và tiêu chí nghiệm thu; chưa tự triển khai |
| Sửa lỗi | Đọc vùng liên quan và caller, sửa nhỏ, xem diff, kiểm hồi quy | Lỗi đã tái hiện được xử lý và kiểm lại trong phạm vi có thể |
| Tiếp tục | Đọc checkpoint và bằng chứng, xử lý acceptance còn thiếu | Theo kết quả gốc, không tính một lượt quét là hoàn thành cả mục tiêu |

Đây là chế độ điều phối của agent, không thêm hoặc đổi tên mode CLI hiện có.
Nếu người dùng chỉ yêu cầu nghiên cứu, tạo báo cáo không đồng nghĩa được sửa
IPA, dữ liệu xác thực, ký/cài ứng dụng hoặc gọi endpoint nhúng.

## 2. Khôi phục đúng tiến độ

1. Tìm checkpoint được AGENTS.md hoặc báo cáo case chỉ định. Dùng đúng tệp
   và schema đó; không tạo một checkpoint cạnh tranh chỉ vì khác tên mong muốn.
2. Đọc mục tiêu, input/hash, kết quả đã kiểm, giả thuyết bị loại, phần đang làm
   và điều kiện còn thiếu. Chỉ kiểm lại danh tính đầu vào khi cần bảo đảm scope.
3. Nếu có báo cáo mới hơn checkpoint, đọc phạm vi, input/hash và bằng chứng
   của chúng. Timestamp chỉ giúp tìm ứng viên; nó không quyết định kết luận đúng.
4. Bổ sung phát hiện có căn cứ vào checkpoint trước khi chọn bước tiếp theo.
   Giữ lịch sử, đánh dấu kết luận bị thay thế và lý do; không xóa bằng chứng cũ.
5. Tiếp đúng phần chưa hoàn thành. Không giải lại decoder hoặc quét toàn bộ
   archive nếu cache/hash và giả định vẫn khớp; chỉ lặp phép kiểm khi có lý do mới.

Ví dụ: checkpoint nói blob chưa giải xong nhưng đã có report parser exact-EOF
với hash cache được kiểm. Đối chiếu report/cache rồi cập nhật tiến độ; không
quay lại vòng tìm plaintext ban đầu. Exact-EOF vẫn chỉ là kết quả cấu trúc.

## 3. Ghi bằng chứng và checkpoint

Giữ nguyên nhãn evidence của [workflow hiện có](workflow-and-acceptance.md).
Thêm nguồn và thời điểm kiểm khi cần phân biệt: đã kiểm phiên này, kết quả
đã ghi từ phiên trước, suy luận, hoặc chưa biết. Kết quả cũ còn giá trị khi
đầu vào và giả định phù hợp; không gọi đọc một test report là đã chạy lại test.

Nếu dự án chưa có checkpoint, tạo một bản ghi gọn ở thư mục case đang dùng:

```text
Mục tiêu và điều kiện hoàn thành:
Phạm vi được sửa / kết quả cần giao:
Đầu vào: đường dẫn, SHA-256, member/slice nếu có:
Đã kiểm: kết luận, loại bằng chứng, đường dẫn report:
Giả thuyết đã loại: lý do và giới hạn phép kiểm:
Đang làm / phần còn thiếu:
Bước tiếp theo: tệp, địa chỉ hoặc lệnh cụ thể, kết quả cần quan sát:
Trở ngại: dữ liệu, khả năng hoặc quyền tối thiểu còn thiếu, nếu có:
```

Đây là nội dung tối thiểu, không bắt đổi schema của checkpoint hiện có.
Lưu quyết định và bằng chứng, không lưu suy nghĩ nội bộ. Không chép key,
token, cookie hoặc dữ liệu ký riêng tư vào checkpoint.

## 4. Chọn phép kiểm đúng lớp

Giữ riêng: parse định dạng → kiểm opcode/operand → mô phỏng cô lập →
build/link → archive/chữ ký → cài/chạy trên thiết bị → tương tác/tác dụng feature.
Một hàng đạt không tự nâng các hàng phía sau thành đạt.

Trước khi dùng lại script, kiểm hash pin, format/version, kiến trúc, kích thước,
default và chính sách output. Helper pin cache nhỏ từ chối cache lớn chưa phải
bằng chứng dữ liệu hỏng. Dùng tham số được hỗ trợ, giữ fixture cũ và chọn kiểm
thử phát hiện lỗi thực tế; không thêm test chỉ khớp câu chữ của skill.

## 5. Giao tệp, sửa và kết thúc

- Giữ cách đặt tên/đường dẫn đã có của dự án. Khi yêu cầu file-only, ghi kết
  quả vào đúng tệp thay vì lặp toàn báo cáo vào chat, trong giới hạn của host.
- Sửa đúng phần cần thiết, bảo toàn thay đổi chưa commit. Không bắt buộc viết
  lại cả tệp; đọc đủ context rồi dùng patch có phạm vi và kiểm diff.
- Báo ngắn trong lúc làm; tiếp tục bước được phép còn hữu ích mà không chờ
  người dùng nhắc lại. Tự giải quyết lựa chọn kỹ thuật nhỏ bằng khảo sát/test.
- Dừng khi đạt acceptance, người dùng dừng/chuyển hướng, hoặc có trở ngại cụ
  thể. Với trở ngại, hoàn tất phần độc lập còn hữu ích và ghi đúng phần thiếu;
  không thử vô hạn hoặc đánh dấu toàn bộ mục tiêu hoàn tất vì một batch đã xong.
- Bàn giao: kết quả chính, đường dẫn đầu ra, kiểm tra thực sự đã chạy, phần
  chưa được xác minh. Không hứa tiếp tục nền sau khi kết thúc lượt.

Luật dự án và skill chỉ hướng dẫn trong phạm vi của host và yêu cầu hiện tại;
không tự cấp quyền ưu tiên, quyền sửa hay quyền thao tác bên ngoài.
