SKILL PHÂN TÍCH MENU IPA AOV

File bắt đầu: SKILL.md

Cấu trúc điều phối:
- SKILL.md: chọn nhánh công việc và tài liệu cần đọc.
- references/research-session.md: chế độ làm việc, checkpoint và tiếp phiên.
- references/: bằng chứng và quy trình kỹ thuật theo từng nhánh.
- scripts/ và assets/: công cụ kiểm chứng và mã/menu mẫu.
Gói dùng độc lập; không cần cài bộ luật Gemini hoặc sao chép GEMINI.md.

Đây là gói tài liệu, công cụ kiểm kê chỉ đọc và mã UIKit tự xây cho menu có chức năng tùy chỉnh. Quy trình tái tạo
primary lịch sử được giữ riêng đúng hash và phạm vi.
Gói skill không chứa IPA, binary trò chơi, SDK biên dịch hoặc thông tin đăng nhập.

Cách dùng với Codex:
1. Giải nén, giữ nguyên thư mục aov-ipa-menu-analysis.
2. Đặt thư mục này trong .agents/skills/ của dự án sử dụng.
3. Yêu cầu: "Dùng $aov-ipa-menu-analysis để giải thích menu của IPA này."

Nếu dùng một công cụ AI khác, gửi SKILL.md cùng thư mục references và yêu
cầu đọc tài liệu tương ứng. Cách tự động nạp/cài skill phụ thuộc công cụ.

Các bảng JSON giữ bằng chứng chi tiết; menu-guide-vi.md là phần tổng hợp
dễ đọc. Những chức năng chưa được xác minh được ghi rõ, không được coi
việc có nhãn giao diện là bằng chứng chức năng đó hoạt động.

Các script cần Python 3.11+ và thư viện chuẩn. Chạy --help để xem cách dùng.
- scripts/review_case.py: tổng hợp theo mode research/diagnose/prepare_rebuild;
  xuất bảng yêu cầu-bằng chứng và vấn đề, không tự tạo IPA. Xem workflow-and-acceptance.md.
- scripts/analyze_variants.py: khảo sát toàn app đã chọn bằng magic Mach-O;
  đối chiếu report bằng --compare, không sửa IPA. Xem references/variant-analysis.md.
- scripts/audit_installation.py: kiểm đóng gói, hash chữ ký và provisioning trước/sau ký;
  không xác minh CMS/trust hoặc bảo đảm cài được. Xem references/installation-and-failures.md.
- scripts/validate_package.py: chỉ đọc, kiểm inventory và SHA-256 của gói.
- scripts/inspect_ipa_menu.py: chỉ đọc, kiểm kê IPA/binary.
- scripts/rebuild_primary_startup.py: tạo IPA riêng cho đúng hash primary;
  từ chối nguồn sai hash/thư mục đầu ra có sẵn. Không chạy IPA, ký hoặc upload.
- scripts/test_variant_analysis.py: bộ kiểm tra hồi quy bằng dữ liệu tổng hợp.

Chạy tất cả regression: python3 -m unittest discover -s scripts -p 'test_*.py' -v
Module signature_checks/profile_checks chỉ phục vụ chẩn đoán, không ký app.
Kết quả trong package-validation.json có scope/lần kiểm; không áp dụng các cờ lịch sử
cho mẫu hoặc phiên mới. Yêu cầu hiện tại quyết định mode, không phải prompt mặc định.

Đọc references/startup-and-testing.md trước khi tái tạo. Prompt đầy đủ và
bản ngắn dùng lại nằm trong references/reuse-prompt-vi.txt.

Đã tái tạo trùng SHA-256 cả IPA và binary thử lịch sử. Người dùng sau đó báo
cài được trên iPhone và dùng ổn (user_report). Chưa có hash sau ký lại hoặc
kiểm thử iOS độc lập từng chức năng. Không coi báo cáo này áp dụng cho A/B.
Khi gửi kết quả, kèm đường dẫn tuyệt đối dạng văn bản để người dùng sao chép.

Tham khảo định dạng skill:
https://developers.openai.com/plugins/concepts/skills
https://developers.openai.com/api/reference/cli

BẢN 6 — NGHIÊN CỨU LÕI MENU VÀ MENU TỰ XÂY
- export_menu_model.py xuất cấu trúc metadata/code fingerprints cho member/class được chọn.
- prepare_native_menu.py kiểm schema và chuẩn bị source UIKit từ cấu hình tùy chỉnh.
- assets/NativeMenuKit/ chứa mã nguyên gốc + ví dụ + XCTest native chưa chạy.
- references/menu-reconstruction-and-integration.md phân biệt UI/state/feature adapter,
  source integration và điều kiện build/link/sign/runtime.
- references/menu-core-research-v6.md ghi nghiên cứu lại primary/A/B từ code thực tế.
- references/menu-v6-validation.json giữ kết quả hiện tại và phần chưa kiểm.
Không có bộ khôi phục toàn bộ source hoặc chèn menu vào mọi IPA tự động.

BẢN 7 — NATIVE BUILD VÀ IPA THỬ
- build_native_menu.py build/link framework iOS ARM64 bằng toolchain/SDK được chỉ định.
- NMKAutoLoader.m hỗ trợ public scene/legacy lifecycle; bốn adapter hiển thị gốc.
- embed_native_menu.py thêm dependency trong zero-padding main, nguồn pin SHA bắt buộc.
- build_menu_demo.py tạo app legacy/scene sạch để kiểm public framework linkage.
- Đã có IPA riêng primary/A/B và hai demo; chưa ký/cài/chạy trên iPhone.
- Source host chỉ compile NMKMenuController.h/.m, không wildcard mọi .m.
- Đọc references/menu-v7-validation.json và binary-menu-integration.md trước khi dùng.


BẢN 8 — FEATURE REGISTRY VÀ UI STUDY
- NMKDemoFeatures.m có 12 handler hiển thị nguyên gốc; factory custom mẫu có 4 ID khác.
- Thêm native handler + feature manifest + menu JSON, giữ nguyên generic loader.
- build_native_menu.py nhận --features-source và --features-manifest theo cặp.
- Renderer thêm text, picker tìm kiếm, disabled state, appearance và sidebar kéo panel.
- inspect_menu_layout.py đọc 24 khoảng method UI primary/A, có listing ARM64 tùy chọn.
- create_menu_study.py tạo UI study theo catalog đúng hash; chức năng chưa có bị disable.
- Đã compile/link 3 framework và tạo 6 demo IPA trước ký. V8 chưa thử runtime iPhone.
- Có 168 Python regression đã chạy; XCTest native chỉ là source, chưa chạy.
- Không khôi phục toàn bộ source gốc, chức năng game hoặc chứng minh giống từng pixel.
Đọc references/menu-customization-v8.md trước, sau đó native-menu-features-v8.md,
native-menu-renderer-v8.md và original-menu-layout-v8.md theo phần cần sửa.
