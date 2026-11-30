SKILL PHÂN TÍCH MENU IPA AOV

File bắt đầu: SKILL.md

Đây là gói tài liệu và công cụ kiểm kê chỉ đọc. Gói không chứa IPA, binary
của trò chơi, thư viện SDK đã biên dịch hoặc thông tin đăng nhập.

Cách dùng với Codex:
1. Giải nén, giữ nguyên thư mục aov-ipa-menu-analysis.
2. Đặt thư mục này trong .agents/skills/ của dự án sử dụng.
3. Yêu cầu: "Dùng $aov-ipa-menu-analysis để giải thích menu của IPA này."

Nếu dùng một công cụ AI khác, gửi SKILL.md cùng thư mục references và yêu
cầu đọc tài liệu tương ứng. Cách tự động nạp/cài skill phụ thuộc công cụ.

Các bảng JSON giữ bằng chứng chi tiết; menu-guide-vi.md là phần tổng hợp
dễ đọc. Những chức năng chưa được xác minh được ghi rõ, không được coi
việc có nhãn giao diện là bằng chứng chức năng đó hoạt động.

scripts/inspect_ipa_menu.py cần Python 3 và thư viện chuẩn. Chạy --help để
xem cách kiểm kê IPA/binary. Không cần chạy ứng dụng hoặc kết nối máy chủ.

Người dùng đã báo bản IPA thử nghiệm dùng được trên máy họ. Nhóm phân tích
chưa chạy kiểm thử độc lập toàn bộ chức năng trên thiết bị iOS.

Tham khảo định dạng skill:
https://developers.openai.com/plugins/concepts/skills
https://developers.openai.com/api/reference/cli
