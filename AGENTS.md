# Tiếp tục công việc và lưu checkpoint

Áp dụng cùng hướng dẫn ở thư mục cha; không mở rộng quyền của tác vụ.

- Hoàn thành kết quả người dùng đã yêu cầu trước khi dừng. Một lượt quét,
  danh sách ứng viên hoặc báo cáo tiến độ không tự hoàn thành mục tiêu.
- Nếu đã xác định được bước tiếp theo có thể thực hiện trong phạm vi được
  phép, thực hiện tiếp ngay; không kết thúc bằng việc yêu cầu người dùng nói
  “làm tiếp”. Dùng commentary để báo tiến độ rồi tiếp tục.
- Chỉ dừng khi đạt tiêu chí hoàn thành, người dùng yêu cầu dừng/chuyển hướng,
  hoặc gặp trở ngại thực sự cần dữ liệu, khả năng hay quyền chưa có. Trước
  khi báo trở ngại, hoàn tất các bước độc lập còn hữu ích; nêu đúng điều thiếu.
- Lưu checkpoint sau phát hiện quan trọng và trước chuyển giao/nguy cơ mất
  context: mục tiêu, input/hash, bằng chứng, kết luận, giả thuyết chưa kiểm,
  cách đã thử và giới hạn, việc đang làm, file/địa chỉ/lệnh tiếp theo, tiêu chí
  còn thiếu. Chỉ lưu tóm tắt bằng chứng và quyết định; không lưu suy nghĩ nội bộ.
- Khi tiếp tục phiên, đọc checkpoint trước. Không khảo sát lại từ đầu hoặc
  chạy lại lượt quét đã đạt nếu nguồn và giả định không đổi. Giữ bằng chứng
  cũ, đánh dấu rõ kết quả bị thay thế và lý do.
- Giữ nguyên IPA/binary gốc. Nghiên cứu không tự cấp quyền sửa mã, ký/cài app,
  gọi endpoint nhúng, hoặc thay đổi điều kiện xác thực.
- Không gọi kết quả tĩnh/mô phỏng là đã hoạt động trên iOS. Thiếu khả năng
  kiểm chứng phải được ghi rõ, không đánh dấu hoàn thành bằng suy đoán.

Delta 2.747.1486 hiện dùng checkpoint thực thi chính:
`artifacts/delta-2747-20261202/research-current.json`.
`TIEN-TRINH.md` cùng thư mục là bản tóm tắt theo lượt nghiên cứu.
