# Đọc quy trình và đối chiếu nguồn trước khi port chức năng

Dùng khi nghiên cứu kết hợp native IPA, InjectFix và tài liệu Android. Bản tổng
hợp đối chiếu ngày 02.12.2026; không thay thế bằng chứng của đúng binary/build.

## Phân loại trước khi lần luồng

| Đường thực thi | Chuỗi cần xác minh | Điều không suy ra được từ bước đầu |
| --- | --- | --- |
| Framework iOS | Mach-O/dependency → dyld → bootstrap → host active → UI/state → native handler → consumer | Có load command không chứng minh framework được chấp nhận hoặc UI xuất hiện |
| Resource InjectFix | resource → giải mã/parse → type/bridge/wrapper/IDMAP → VM → state → consumer | Parse đến EOF không xác nhận opcode, chữ ký hoặc từng tính năng |
| Loader/payload Android | ELF/ABI → loader → đúng payload được map → khởi tạo dữ liệu → UI/consumer | JNI_OnLoad/injector success không xác nhận version mới, đăng nhập hay gameplay |

Định danh từng module bằng hash/build/architecture/platform. Theo một control
cụ thể tới default, nơi lưu, callback và consumer, không chỉ thống kê nhãn.
Nếu yêu cầu port chức năng, một menu demo chỉ hoàn tất phần UI; tiếp tục ghi rõ
cạnh thiếu và điều kiện triển khai, không đổi tên demo thành feature đã port.

## Những điều nguồn chính thức làm thay đổi cách điều tra

### Unity 2022.3: tên type tồn tại chưa đủ

[Scripting restrictions](https://docs.unity3d.com/2022.3/Documentation/Manual/ScriptingRestrictions.html)
nêu reflection được hỗ trợ trên AOT nhưng mã chỉ được tham chiếu động có thể
không tồn tại ở runtime; Reflection.Emit không được hỗ trợ trên nền tảng AOT.
Không diễn giải điều đó thành mọi reflection hoặc generic đều bị cấm. Phải
đối chiếu đúng instantiation, chữ ký và runtime của build đang nghiên cứu.

[Managed code stripping](https://docs.unity3d.com/2022.3/Documentation/Manual/ManagedCodeStripping.html)
giải thích Unity linker có thể bỏ mã dùng qua reflection mà phân tích tĩnh không
nhận ra. Với source host, kiểm Preserve/link.xml hoặc dependency annotation phù
hợp và test build thiết bị. Với IPA-only, không giả định có thể bổ sung mã đã bị
strip bằng cách sửa danh sách tên assembly. Đây là hướng chẩn đoán, chưa phải
nguyên nhân đã được chứng minh ở NSMOD.

### Tencent: hotfix phụ thuộc preprocessing và build platform

[Quick start](https://github.com/Tencent/InjectFix/blob/5ba42eb8f63fe37134a3c78690f97d8425e13588/Doc/quick_start_en.md)
và [editor example](https://github.com/Tencent/InjectFix/blob/5ba42eb8f63fe37134a3c78690f97d8425e13588/Doc/example_en.md)
phân biệt preprocess/inject với tạo patch/fix. Editor/device conditional defines
có thể tạo lời gọi khác nhau. Phân biệt từ "Inject" ở công cụ preprocess này
với process injection Android; chúng không phải một bước hay một cơ chế.
Kiểm bridge, wrapper và IDMAP đúng revision trước khi mô tả callback thành công.
Đối với opcode, dùng [ghi chú decoder](injectfix-decoder-validation.md), không
áp numeric enum công khai trực tiếp cho mẫu game.

### Apple: phân biệt lỗi nạp với lỗi sau khởi tạo

[TN2435](https://developer.apple.com/library/archive/technotes/tn2435/_index.html)
phân loại lỗi framework thiếu, sai architecture, sai loại bundle và lỗi tìm
dependency. Khi dyld báo image not found/wrong architecture, kiểm packaging và
linkage trước khi sửa handler. Chỉ có log bootstrap mới chuyển điều tra sang
host/lifecycle/state; không thấy log cũng có thể do main queue hoặc việc thu log.
Đây là tài liệu lưu trữ về framework, không phải chứng nhận trust cho IPA đã sửa.

### Android: cùng ARM64 không đồng nghĩa cùng hợp đồng binary

[NDK ABIs](https://developer.android.com/ndk/guides/abis) mô tả ABI gồm định dạng
binary, calling convention và các quy ước hệ thống, không chỉ instruction set;
Android dùng ELF. Khi chuyển ý tưởng sang iOS, xác minh lại format, dependency,
runtime và địa chỉ thay vì chuyển offset. Chỉ tái sử dụng thuật toán có source
và hợp đồng dữ liệu đã hiểu; bảng offset không tự cung cấp implementation.

### Python: bước con thành công phải có bằng chứng riêng

[subprocess Python 3.11](https://docs.python.org/3.11/library/subprocess.html)
phân biệt CompletedProcess.returncode với ngoại lệ khi check=True. Đối chiếu
caller thực sự dùng kết quả thế nào. Một bước bỏ returncode hoặc một verifier
không gom False không chứng minh thành công qua exit status/banner. Tuy nhiên
exit 0 đúng cũng chỉ xác nhận phạm vi phép kiểm, không xác nhận UI/gameplay.

## Đọc lịch sử thay đổi trước khi chọn một đề xuất

Trong bộ Drive Zelow, phân biệt ba scope:

| Tài liệu | Thời điểm được ghi | Phạm vi |
| --- | --- | --- |
| mission9_feature_gate.md | 11.11.2026 | Đề xuất/triển khai tĩnh, cuối tài liệu còn chờ runtime |
| zelow_v6_patch.py | Ghi sửa 15.11.2026 | Ghi nhận hồi quy và tắt mặc định một thay đổi ESP |
| RUNTIME_CHECK/RAM_CLUES | 20.11.2026 | Loader gốc, payload cache 2.2.6; chưa xác nhận UI/feature |

Ngày mới hơn không tự chứng thực đề xuất cũ: phải cùng artifact, hash, cấu hình
và đường chạy. Giữ các kết luận lịch sử như user-supplied report, không biến
nhãn "reviewer passed" trong tài liệu thành kiểm chứng độc lập của phiên này.
Xem [case Android](android-zelow-reference.md) để biết lỗi báo thành công đã đọc.

`unpack_tgpa.py:86–120` tạo executable mapping và gọi stub từ mẫu qua ctypes.
Đó là native execution, dù tên script là unpack; chưa được chạy trong case này.
Phân loại công cụ bằng side effect thực tế: đọc tĩnh, diễn giải giới hạn, gọi
native từ mẫu, sửa file hay thao tác thiết bị. Không import/execute script tải
về chỉ để lấy constants khi có thể đọc AST hoặc metadata.

## Chốt một kết luận có thể kiểm lại

Mỗi kết luận ghi: mẫu/hash/build, nguồn hoặc dòng mã, phạm vi đã quan sát, điều
chưa biết và phép kiểm phân biệt giả thuyết. Tài liệu nền tảng giải thích cơ chế;
source cho biết đường mã; chỉ thiết bị/trace đúng bản mới xác nhận đường đó chạy.
Giữ riêng lỗi khởi động, UI, chức năng và xử phạt tài khoản. Chưa có nguyên nhân
ban xlrvyhx/V2 được xác minh; NSMOD chưa từng được người dùng áp dụng.

## Kiểm công cụ đang dùng trước khi tin kết quả âm tính

Case Drive đã có ca tái hiện: regex wildcard bỏ byte 0A, parser operand bỏ shift
index. Vì vậy "không tìm thấy" phải gắn phạm vi/correctness của scanner; dữ liệu
fallback bằng 0 trong decoder không được nâng thành CPU state đã xác minh.

[JNI specification](https://docs.oracle.com/en/java/javase/17/docs/specs/jni/invocation.html#jni_onload)
định nghĩa kết quả JNI_OnLoad theo version, không theo feature acceptance.
[JNI tips](https://developer.android.com/ndk/guides/jni-tips) mô tả JNIEnv theo
thread; [Unity native plug-in](https://docs.unity3d.com/2022.3/Documentation/Manual/NativePluginInterface.html)
tách lifecycle và render-thread callbacks. Các hợp đồng này chỉ là hướng kiểm
với đúng loại module; không suy một lỗi thread/render đã xảy ra khi thiếu trace.

Để tránh lặp lỗi parser operand, đọc [hợp đồng ARM64](arm64-decoder-contracts.md).
Có tool đọc typed operands giới hạn range và fixture đã test; phân biệt metadata
instruction với caller/callee ABI, alias X/W và semantics của đúng nền tảng.
