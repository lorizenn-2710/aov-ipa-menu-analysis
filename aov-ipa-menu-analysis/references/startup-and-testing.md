# Khởi động và kết quả kiểm thử

## Mẫu được nghiên cứu

IPA gốc: `66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac`.

AWSCognito gốc, arm64: `d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2`.

Đây là SHA-256. Xem manifest để kiểm tra các dữ liệu đóng gói. Phần menu được nghiên cứu trên binary gốc, không phải source code ban đầu.

## Luồng đã xác định

`kgvn` tải `UnityFramework` trước lời gọi khởi tạo UIApplication theo đường bootstrap đã đọc. UnityFramework liên kết AWSCognito. Constructor của thành phần menu đăng ký thông báo launch, sau đó đợi khoảng ba giây trên main queue.

Đường tích hợp tiếp theo:

```text
MenuLoad được tạo/lưu
  → checkAndExecutePaidBlock
  → cấu hình APIClient
  → bộ xác thực gọi continuation
  → continuation đưa công việc lên main queue
  → initTapGes chọn cửa sổ
  → TDMenuController.shared.installInWindow:
```

Continuation này không có tham số dữ liệu xác thực và không có biến capture. Phân tích tham chiếu trực tiếp chưa thấy phần menu đọc vùng BSS trạng thái SDK đã ánh xạ. Truy cập heap qua alias, địa chỉ tính toán và helper gián tiếp vẫn nằm ngoài bằng chứng âm tính này.

## Điều kiện quan trọng

- `installInWindow:` trả về nếu cửa sổ hoặc root controller chưa tồn tại. Đường khởi tạo đã xem không có lần thử lại rõ ràng.
- Bản thử chuyển sang continuation sớm hơn khoảng thời gian người dùng nhập key. Nếu menu không hiện, cần kiểm tra thời điểm cửa sổ sẵn sàng; chưa có quan sát xác nhận lỗi timing trên thiết bị.
- Binary đã chỉnh sửa làm hash CodeDirectory của framework và CodeResources của app cha mất khớp. Việc cài cần ký lại framework và app chứa nó.
- Giữ riêng Bundle ID là điều kiện để cài song song trên iOS; khả năng đăng nhập và dịch vụ của từng bản cần được quan sát thực tế.

## Những gì đã được kiểm tra

- Bản thử chỉ đổi một vùng lệnh bốn byte trong AWSCognito; nội dung các mục archive khác được đối chiếu giữ nguyên.
- Đã kiểm tra tính toàn vẹn ZIP và đường chuyển tiếp stack/return/register ở đoạn sửa.
- Đã tải lại IPA thử nghiệm qua trang chia sẻ công khai trong browser context mới và kiểm tra SHA-256 khớp bản local.
- Người dùng sau đó cho biết sử dụng được. Báo cáo này không mở rộng lời xác nhận đó thành việc mọi tính năng đã qua kiểm thử.

## Khi bổ sung quan sát runtime

Ghi bản IPA/hash, iOS, Bundle ID, mục menu được thử, trạng thái trước/sau, kết quả và thao tác tái hiện. Tách lỗi cài/ký, lỗi không hiện menu, lỗi lưu lựa chọn và lỗi riêng của chức năng. Chỉ yêu cầu log liên quan; không đưa mật khẩu, chứng chỉ ký riêng tư hoặc token lên gói chia sẻ.
