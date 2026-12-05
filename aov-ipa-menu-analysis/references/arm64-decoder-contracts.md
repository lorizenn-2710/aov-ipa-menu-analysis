# Hợp đồng ARM64 cho decoder và phân tích callback

Đọc khi phân tích chuỗi obfuscated, state, callback hoặc tham khảo decoder có
thao tác tách op_str. Kết quả fixture ngày 02.12.2026, Capstone 5.0.7; không chạy
instruction ARM hoặc mã native của mẫu.

## Operand có cấu trúc và giới hạn của disassembler

[Capstone Python](https://www.capstone-engine.org/lang_python.html) có detail
mode để lấy operand và thông tin instruction thay vì suy toàn bộ từ chuỗi hiển
thị. Tài liệu tutorial có ví dụ/API lịch sử; cần kiểm binding/version cài thực tế.

Fixture đã được assemble bằng LLVM rồi đọc lại, không thực thi:

| Trường hợp | Dữ liệu đã quan sát bằng Capstone 5.0.7 |
| --- | --- |
| LDR với X index, LSL #3 | Operand memory giữ index x2 và shift 3 |
| LDR với W index, UXTW #2 | Giữ index w5, extension và shift 2 |
| Pre-index +8 | writeback true, displacement memory +8 |
| Post-index +8 | writeback true, displacement memory 0 và immediate +8 riêng |
| MOV W0 | Register đích được ghi là w0; cần mô hình alias/width để suy x0 |
| BL | Metadata regs_access trong fixture chỉ ghi LR, không liệt kê tác động toàn bộ callee |

Không coi regs_access là đầy đủ ngữ nghĩa CPU hoặc ABI. Tool chỉ đánh dấu
call_boundary, callee_effects=unknown; không giả định mọi giá trị register trước
call vẫn sống sau call. Không dùng linear decode như callgraph/control-flow proof.
Một đoạn data tình cờ decode được vẫn không thành code hợp lệ.

## Độ rộng register và lời gọi hàm

[Arm A64 register guide](https://support.arm.com/documentation/102374/0102/Registers-in-AArch64---general-purpose-registers)
giải thích ghi W register sẽ zero phần trên của X register tương ứng. Decoder
không được giữ x0/w0 như hai ô trạng thái độc lập, cũng không được giữ nguyên
high bits sau W write. Unknown register/byte vẫn là unknown, không tự thay bằng
0 chỉ để sinh được plaintext.

[AAPCS64](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst)
phân loại register tham số/kết quả, caller-saved và callee-saved. Sau một call
chưa phân tích, phải xét trạng thái có thể bị clobber và tác động bộ nhớ; chỉ giữ
giá trị khi có chứng cứ. r18 là platform-specific, không mặc định là scratch.
Nguồn AAPCS64 được đọc ở revision tài liệu hiển thị 2026Q3; phiên bản/source cụ
thể của app vẫn phải pin riêng.

[Apple ARM64 ABI](https://developer.apple.com/documentation/xcode/writing-arm64-code-for-apple-platforms.md)
nêu x18 được dành riêng, SP cần căn chỉnh 16 byte và có khác biệt về đối số nhỏ,
stack arguments, variadic và một số quy ước C++. Không chuyển nguyên callback
prototype/stack layout từ Android ELF sang iOS Mach-O chỉ vì cùng instruction set.
Chọn đúng nền tảng/prototype trước khi suy state hoặc chuẩn bị code tương ứng.

Các quy tắc trên không chứng minh lỗi ấy đã xảy ra trong NSMOD, Zelow hoặc V2.
Muốn quy lỗi cho sample, cần chỉ ra instruction/path/context đúng hash và có
phép kiểm phân biệt với các giả thuyết còn lại.

## Công cụ đọc có giới hạn

`scripts/inspect_arm64_operands.py` chỉ đọc một khoảng raw ARM64 little-endian
tối đa 16 KiB. Người gọi xác định đúng slice, file offset, địa chỉ và code boundary.
Nó không phân tích ELF/Mach-O, resolve import, mô phỏng register hoặc sửa binary.
CLI trả 2 khi còn byte chưa decode; không bật skipdata để giả vờ decode hết.

```sh
python3 scripts/inspect_arm64_operands.py \
  --file /path/to/code.bin --offset 0 --length 0x20 --address 0
```

Kết quả có SHA của range, version Capstone, operand typed, writeback và ranh giới
call. Đó không phải chứng nhận cả file đúng build hoặc opcode thực sự được chạy.
Giữ dữ liệu chi tiết chỉ cho đoạn đang điều tra; không dump vùng credential.

Kiểm tra hành vi:

```sh
cd scripts
python3 -B -m unittest test_arm64_operands -v
```

Năm test đã đạt: shift/extend, pre/post-index, unknown callee effects, word không
decode được, giới hạn range/address; có kiểm file fixture giữ nguyên. Đây là
disassembly/tool tests, không phải CPU emulation, XCTest hay kiểm chứng game.

Artifact nguồn fixture, object/raw bytes và JSON quan sát:
`/home/phuc/Bản tải về/ipa_crack/artifacts/arm64-tool-review-20261202/`.
