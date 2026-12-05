# Kiểm chứng decoder trước khi lần callback InjectFix

## Kết quả từ vòng nghiên cứu NSMOD 02.12.2026

Đã đối chiếu source chính thức, tài liệu tạo hotfix và parser của nghiên cứu AoV.
Không chạy parser bên thứ ba hay bytecode của mẫu; đọc source/AST và kiểm dữ liệu
bằng parser giới hạn biên đã có.

### Numeric opcode không dùng chung

[Instruction.cs của Tencent](https://github.com/Tencent/InjectFix/blob/5ba42eb8f63fe37134a3c78690f97d8425e13588/Source/VSProj/Src/Core/Instruction.cs)
khai báo 181 opcode, `StackSpace=180`. Trong NSMOD, cả 2947 body được lập chỉ mục
đều có record đầu là opcode 146. [Nghiên cứu AoV 1.60.1.9](https://tien0246.github.io/post/aov/)
cũng ghi nhận stack setup bằng 146. Vì vậy không áp enum upstream trực tiếp để
disassemble NSMOD; việc một opcode khớp bản cũ chưa chứng minh cả bảng khớp.

### Parser tham khảo không phải oracle về ngữ nghĩa

[Parser AoV, commit 0618f631](https://github.com/tien0246/iFix-parse/blob/0618f631bb40681bb1828597eab0cfdebf8b983c/parse.py)
có các giới hạn cần tránh khi nghiên cứu bản mới:

- Renderer của `InlineMethod` dùng `operand & 0xffff` để tra extern-method nếu
  chỉ số nằm trong bảng. Nó chưa tách đích body VM nội bộ khỏi đích extern; có
  thể hiển thị một tên có thật nhưng sai đích.
- `Newobj` được đưa vào `InlineType`; không dùng cách hiển thị đó để xác nhận
  constructor mà chưa kiểm runtime.
- Phần đọc generic parameter dạng chuỗi không giữ match-string trong danh sách
  tham số. Không dùng chữ ký hiển thị như chữ ký đầy đủ của metadata.

[VM chính thức](https://github.com/Tencent/InjectFix/blob/5ba42eb8f63fe37134a3c78690f97d8425e13588/Source/VSProj/Src/Core/VirtualMachine.cs)
phân biệt `Call/Callvirt` tới body nội bộ, `CallExtern/Newobj` qua externMethods,
và `Callvirtvirt` qua vtable. Đây là tham chiếu kiến trúc; phải xác minh ánh xạ
opcode/operand trong runtime game trước khi gán từng record của NSMOD vào lớp đó.

### Hợp đồng build hotfix cần đúng host

[Quick start của Tencent](https://github.com/Tencent/InjectFix/blob/5ba42eb8f63fe37134a3c78690f97d8425e13588/Doc/quick_start_en.md)
mô tả preprocessing trước khi hotfix và cảnh báo conditional compilation giữa
Editor/thiết bị có thể tạo khác biệt về lời gọi. Vì vậy chỉ có tên assembly hoặc
cùng magic chưa xác nhận tương thích. Với source host riêng, dùng đúng build
template/platform defines và bridge; với IPA-only, phải kiểm metadata/runtime
thực tế thay vì coi việc build được C# hoặc UIKit là hotfix hợp lệ.

## Cách áp dụng trong công việc tiếp theo

1. Pin source/sample hash và runtime build. Kiểm structural parse độc lập với
   semantic decode. Những record chứa số 64 bit hoặc switch table có thể là dữ
   liệu, không được quét lexical rồi coi mọi record là instruction độc lập.
2. Xác minh nhóm opcode cần cho cạnh đang lần: load-string, load/store state,
   lời gọi nội bộ, extern, virtual/delegate và branch. Giữ unknown khi chưa rõ.
3. Mỗi reference ghi loại bảng, index, chữ ký và phạm vi đã xác minh. Một số nguyên
   vừa nằm trong khoảng body vừa nằm trong extern table không tự chọn được đích.
4. Giữ generic match-string và parameter order. Không làm mất dữ liệu rồi tuyên
   bố chữ ký khớp.
5. Khi dùng một ánh xạ cũ như giả thuyết, gắn nhãn candidate; kiểm chỉ số/biên chỉ
   là điều kiện cần. Chỉ ghi cạnh callback có chứng cứ, không dùng độ đẹp của
   output disassembly làm bằng chứng tương thích.

Evidence và script tái kiểm nằm trong:
`/home/phuc/Bản tải về/ipa_crack/artifacts/nsmod-3105-20261202/`:
`check_decoder_assumptions.py`, `decoder-assumptions-review.json`,
`hotfix-body-index.json`. JSON lưu SHA các source đã đọc. Chưa có VM runtime
đúng build được xác minh để hoàn tất đồ thị menu NSMOD, chưa port chức năng game.
