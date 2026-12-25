# Chess Ngu Lon — Stockfish Click Assistant

Ứng dụng Windows quan sát bàn cờ trên màn hình, nhận diện vị trí, hỏi Stockfish **một nước tốt nhất**, rồi thực hiện nước đó bằng **hai lần click chuột riêng biệt**; nếu là phong cấp thì thêm click thứ ba để chọn đúng quân:

1. Di chuyển con trỏ tới tâm ô nguồn và click.
2. Chờ một khoảng ngắn.
3. Di chuyển tới tâm ô đích và click.

**Không kéo-thả, không giữ chuột.** Tọa độ của cả 64 ô do bạn hiệu chỉnh và được lưu cục bộ. Ứng dụng dùng cả 64 điểm này để tự suy ra khung bàn cờ, chụp riêng vùng đó và nới thêm một dải viền xung quanh trước khi nhận diện quân.

## Phím tắt và nút

- **BẮT ĐẦU / DỪNG** trong cửa sổ, hoặc nhấn **Tab** ở bất kỳ đâu để bật/tắt quét và click tự động.
- Nhấn **F8** ở bất kỳ đâu để ẩn/hiện cửa sổ điều khiển. Ẩn cửa sổ không làm dừng ứng dụng.
- **HIỆU CHỈNH 64 Ô** lần lượt yêu cầu: a1, a2, …, a8, b1, …, h8. Mỗi lần chỉ click một lần vào tâm ô đang được hỏi. 64 điểm click cũng dùng để khoanh vùng chụp bàn cờ; ứng dụng không cần dò toàn màn hình.
- **Tự nhấn Tab sau lỗi (giây):** đặt K giây. Khi lỗi “Vị trí mới không khớp đúng một nước hợp lệ” xuất hiện, app chờ K giây rồi phát đúng một lần sự kiện Tab. Không lặp theo chu kỳ khi lỗi vẫn còn trên màn hình. Chỉ lên lịch lại sau khi app đã đồng bộ được một vị trí hợp lệ rồi gặp lỗi mới.
- Ứng dụng đợi đúng lượt bên bạn mới phân tích và click. Nước của đối phương được nhận diện trước khi cập nhật lượt.

## Cài đặt trên Windows 10/11

1. Cài Python Install Manager. Bộ cài dùng lệnh **pymanager** (không dùng alias py để tránh xung đột launcher) và tự cài Python 3.14 nếu máy chưa có. Bạn có thể giữ Python 3.15; dự án dùng môi trường riêng Python 3.14 vì ONNX Runtime trên Windows chưa có wheel CPython 3.15.
2. Tải ZIP của repo này bằng **Code → Download ZIP**, rồi giải nén.
3. Chạy file setup_windows.bat.
4. Mỗi lần dùng, chạy run_windows.bat.

Có thể cài bằng PowerShell ngay trong thư mục dự án:

~~~powershell
pymanager install 3.14
pymanager exec -V:3.14 -I -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
~~~

Lần đầu chạy, ứng dụng tải mô hình nhận diện bàn cờ (khoảng 170 MB) và bản Stockfish Windows x86-64 ổn định mới nhất từ GitHub chính thức nếu máy chưa có. Những file này được lưu trên máy; engine không được đưa vào GitHub.

## Thiết lập lần đầu

1. Mở bàn cờ trên màn hình muốn quan sát, giữ nguyên kích thước/vị trí bàn trong lúc dùng.
2. Mở ứng dụng và chọn đúng màn hình.
3. Nhấn **HIỆU CHỈNH 64 Ô**.
4. Làm theo lần lượt từ **a1** đến **h8**. Khi ứng dụng hỏi ô nào, click vào tâm đúng ô đó. Tọa độ được tự lưu vào settings.json.
5. Chọn bên bạn chơi (Trắng hoặc Đen).
6. Chọn **lượt đang đi** đúng với vị trí đang hiện trên màn hình. Ứng dụng tự loại quyền nhập thành không còn khả thi dựa trên vị trí vua/xe; nếu thế cờ cho thấy bên đang chọn không đúng lượt (vua bên kia đang bị chiếu), ứng dụng sẽ tự sửa lượt đi. Trường hợp vua và xe còn ở ô gốc nhưng trước đó đã di chuyển rồi quay về, ảnh tĩnh không thể biết lịch sử này.
7. Nhấn **BẮT ĐẦU** hoặc **Tab**. Ứng dụng chụp màn hình, tự cắt vùng bàn cờ theo 64 tọa độ đã lưu rồi chờ đến lượt bên bạn.
8. Mở mục **Hiệu chỉnh riêng 32 tọa độ phong cấp**. Chọn từng mục (ví dụ **Tốt a → Mã**), mở menu phong cấp thử trên bàn cờ, rồi nhấn **HIỆU CHỈNH MỤC NÀY** và click đúng vị trí quân Mã trong menu. Lặp riêng cho từng file a–h và từng quân Hậu/Xe/Tượng/Mã. Mỗi tọa độ được lưu ngay vào settings.json.

## Thời gian suy nghĩ thích ứng

Stockfish phân tích thăm dò ngắn với MultiPV để ước lượng độ rõ ràng của vị trí, sau đó cấp thời gian tìm kiếm theo độ phức tạp. Nước ép buộc hoặc dễ nhận ra được trả về nhanh; vị trí có nhiều phương án sát nhau và nhiều yếu tố chiến thuật có thể dùng tới mức tối đa đã đặt (mặc định **180 giây**). Chỉ một nước cuối cùng được hiển thị và thực hiện.

Đây là heuristic ước lượng độ khó, không phải thước đo tuyệt đối. Ứng dụng không đọc đồng hồ trên trang cờ. Khi bắt đầu theo dõi giữa ván, ảnh chỉ cho bố trí quân; bạn phải chọn đúng bên đang tới lượt và quyền nhập thành còn lại.

## Lưu ý quan trọng

- Bộ nhận diện chỉ nhận ảnh vùng bàn cờ được suy ra từ 64 điểm click, không đưa toàn bộ ảnh màn hình vào bộ nhận diện. Vùng chụp bao phủ cả bàn và thêm khoảng đệm xung quanh.

- **Click-to-move:** ứng dụng click ô nguồn rồi click ô đích. Không dùng mouse-down + drag.
- Hiệu chỉnh khi bàn cờ ở đúng kích thước, vị trí, màn hình và hướng bạn sẽ dùng. Nếu di chuyển hoặc thay đổi kích thước bàn cờ/màn hình, cần hiệu chỉnh lại.
- 64 tọa độ, 32 tọa độ phong cấp và thời gian tự Tab đều được lưu ngay trong `settings.json`, nạp lại khi mở app; không mất khi thoát app hoặc tắt máy. Xóa thư mục dự án/file settings thì dữ liệu sẽ mất.
- Tên 64 ô là tọa độ cờ vua đại số. Nếu bàn cờ xoay 180 độ, hãy đảm bảo bạn gán đúng tên ô theo tọa độ thật.
- Ảnh tĩnh không cung cấp lịch sử en-passant, nên nước bắt tốt qua đường có thể không được nhận diện nếu bắt đầu đúng vào tình huống đặc biệt đó.
- Nếu nhận diện không chắc chắn hoặc click không làm bàn cờ đổi đúng vị trí, ứng dụng sẽ dừng thay vì click lặp. Riêng lỗi “vị trí mới không khớp đúng một nước hợp lệ” có thể tự khởi động lại một lần sau thời gian Tab bạn cấu hình.
- Nước phong cấp được thực hiện bằng ba click: ô nguồn, ô đích, rồi tọa độ riêng cho quân Hậu/Xe/Tượng/Mã của file tốt đó. Ví dụ tốt a phong Mã dùng tọa độ riêng `a_n`; tốt a phong Hậu dùng `a_q`; tốt b phong Mã là `b_n`. Tổng cộng 32 tọa độ độc lập. Nếu tọa độ đúng mục chưa được lưu, app báo chính xác mục còn thiếu và không click nhầm.
- Hãy thử hiệu chỉnh và thao tác click trên bàn cờ thử nghiệm/offline trước. Chỉ sử dụng hỗ trợ tự động trong môi trường cho phép.
- Ứng dụng dành cho Windows vì dùng global keyboard/mouse listeners.

## Kiểm thử vùng chụp

Trong môi trường đã cài requirements-dev.txt, chạy `python -m pytest -q` để kiểm tra suy ra vùng bàn cờ từ 64 điểm, xử lý tọa độ màn hình phụ và tự làm sạch quyền nhập thành.

## Cấu trúc

~~~text
app.py
core/
  board_region.py
  __init__.py
  engine.py
  hotkeys.py
  mouse_clicker.py
  recognition.py
  timing.py
tests/
  test_board_region.py
  test_position_setup.py
  test_promotions.py
requirements.txt
setup_windows.bat
run_windows.bat
settings.json       # tạo cục bộ sau khi hiệu chỉnh; không đưa lên GitHub
engines/            # engine tải về cục bộ; không đưa lên GitHub
~~~

## Nguồn và giấy phép

- [Stockfish](https://github.com/official-stockfish/Stockfish) dùng giấy phép GPL-3.0. Ứng dụng tải bản Windows chính thức lúc chạy thay vì commit file thực thi vào repo.
- [chessimg2pos](https://pypi.org/project/chessimg2pos/) nhận diện ảnh bàn cờ thành vị trí.
- [python-chess](https://python-chess.readthedocs.io/) xử lý nước hợp lệ và giao tiếp UCI.
- [pynput](https://pynput.readthedocs.io/) cung cấp global keyboard/mouse hooks và điều khiển click.
