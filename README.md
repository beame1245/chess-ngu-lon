# Chess Ngu Lon — Stockfish Click Assistant

Ứng dụng Windows quan sát bàn cờ trên màn hình, nhận diện vị trí, hỏi Stockfish **một nước tốt nhất**, rồi thực hiện nước đó bằng **hai lần click chuột riêng biệt**; nếu là phong cấp thì thêm click thứ ba để chọn đúng quân:

1. Di chuyển con trỏ tới tâm ô nguồn và click.
2. Chờ một khoảng ngắn.
3. Di chuyển tới tâm ô đích và click.

**Không kéo-thả, không giữ chuột.** Tọa độ của cả 64 ô do bạn hiệu chỉnh và được lưu cục bộ. Ứng dụng dùng cả 64 điểm này để tự suy ra khung bàn cờ, chụp riêng vùng đó và nới thêm một dải viền xung quanh trước khi nhận diện quân.

## Phím tắt và nút

- **Hiệu chỉnh vùng đồng hồ:** chọn hướng bàn, chọn đồng hồ Trắng/Đen, nhấn nút hiệu chỉnh rồi click hai góc đối diện bao quanh phần số thời gian. Cần lưu cả hai đồng hồ cho mỗi hướng bàn bạn sử dụng. Khi chơi, giữ đồng hồ hiển thị và không bị cửa sổ khác che.

- **BẮT ĐẦU / DỪNG** trong cửa sổ, hoặc nhấn **Tab** ở bất kỳ đâu để bật/tắt quét và click tự động.
- Nhấn **F8** ở bất kỳ đâu để ẩn/hiện cửa sổ điều khiển. Ẩn cửa sổ không làm dừng ứng dụng.
- **HIỆU CHỈNH 64 Ô** có hai hồ sơ: **Trắng ở dưới** và **Đen ở dưới**. Mỗi hồ sơ yêu cầu a1, a2, …, a8, b1, …, h8 theo ký hiệu ô ở hướng bàn đó. Cả hai bộ được lưu riêng. 64 điểm click dùng để khoanh vùng chụp bàn cờ.
- **Tự nhấn Tab sau lỗi (giây):** đặt K giây. Trước khi coi là mất đồng bộ, app thử khớp chuỗi tối đa 2 nước hợp lệ để bù các ảnh quét bị bỏ lỡ. Chỉ khi cùng một vị trí vẫn không khớp sau 4 lần nhận diện ổn định, app mới dừng và hẹn đúng một lần Tab sau K giây. Không Tab lại sau từng nước hợp lệ.
- Ứng dụng xác định bên bạn bằng cách đối chiếu màu quân nhận diện với 64 tọa độ đã hiệu chỉnh; cách này kiểm tra trực tiếp quân Trắng/Đen đang nằm ở đâu, không chỉ tin vào nhãn orientation của mô hình. Màu này được khóa trong phiên.
- Khi bạn nhấn Tab để dừng thủ công, màu quân được xóa khỏi phiên; nhấn Tab để bắt đầu lại sẽ nhận diện cạnh dưới một lần nữa. Riêng Tab tự động sau lỗi đồng bộ giữ nguyên màu quân đã nhận diện.
- Ô **Lượt đang đi** mặc định là **Tự nhận từ đồng hồ**. Ở đầu phiên, ứng dụng lấy mẫu hai đồng hồ qua vài ảnh liên tiếp để biết bên nào đang đếm ngược. Ngay khi đã xác định lượt đầu và tạo được trạng thái bàn, ứng dụng tắt hẳn việc lấy mẫu đồng hồ. Các lượt sau được cập nhật từ nước đi hợp lệ trên bàn cờ; không quan sát đồng hồ lại mỗi lượt. Có thể chọn Trắng/Đen làm phương án dự phòng ban đầu nếu trang cờ không có đồng hồ hiển thị.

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
4. Hiệu chỉnh bộ **Trắng ở dưới** từ a1 đến h8. Nếu bàn cờ tự xoay khi đổi bên, đổi lựa chọn sang **Đen ở dưới** và hiệu chỉnh riêng bộ thứ hai từ a1 đến h8 theo nhãn ở hướng đó. Hồ sơ cũ `square_centers` được tự giữ lại làm bộ Trắng.
5. Mở mục **Hiệu chỉnh vùng đồng hồ**. Với hướng bàn hiện tại, chọn **Đồng hồ Trắng**, nhấn hiệu chỉnh rồi click góc trên-trái và góc dưới-phải bao quanh phần số giờ; lặp lại với **Đồng hồ Đen**. Nếu bạn dùng cả hai hướng bàn, hiệu chỉnh đủ hai đồng hồ cho cả Trắng ở dưới và Đen ở dưới. Có thể nhấn F8 để ẩn cửa sổ ứng dụng trong lúc click vùng đồng hồ.
6. Để **Lượt đang đi** ở **Tự nhận từ đồng hồ**. Đồng hồ nào thay đổi theo thời gian là bên đang tới lượt. Ứng dụng tự nhận màu quân ở cạnh dưới, không cần chọn màu thủ công. Nếu nền tảng không hiển thị đồng hồ, có thể chọn Trắng/Đen làm lượt ban đầu dự phòng.
7. Nhấn **BẮT ĐẦU** hoặc **Tab**. Ứng dụng đối chiếu màu quân với tọa độ để nhận diện bạn là Trắng hay Đen, lấy mẫu đồng hồ chỉ ở đầu phiên để xác định lượt đầu, sau đó tắt lấy mẫu đồng hồ và theo dõi lượt từ những nước đi hợp lệ.
8. Trong mục tọa độ phong cấp, chọn riêng **Trắng ở dưới** hoặc **Đen ở dưới**. Với mỗi hướng, hiệu chỉnh 32 mục **Ô cuối a–h × Hậu/Xe/Tượng/Mã**. Ví dụ tốt từ b7 ăn sang c8 rồi phong Mã thì dùng **Ô cuối c → Mã**, không phải cột xuất phát b. Mở menu phong cấp thử, chọn mục, nhấn **HIỆU CHỈNH MỤC NÀY** và click vị trí quân đúng. Mỗi điểm lưu ngay.
9. Màu quân được nhận diện lại khi bạn tự nhấn Tab để dừng rồi nhấn Tab bắt đầu phiên mới. Nếu ứng dụng tự Tab để khôi phục lỗi đồng bộ, màu quân và trạng thái lượt đang theo dõi được giữ lại.

## Thời gian suy nghĩ thích ứng

Stockfish phân tích thăm dò ngắn với MultiPV để ước lượng độ rõ ràng của vị trí, sau đó cấp thời gian tìm kiếm theo độ phức tạp bằng đường cong dốc hơn: nước có phương án tốt rõ ràng được trả về nhanh, vị trí trung bình không tự động tiêu tốn hàng chục giây, còn thế cờ cực kỳ phức tạp vẫn có thể dùng tới mức tối đa đã đặt (mặc định **180 giây**). Chỉ một nước cuối cùng được hiển thị và thực hiện.

Đây là heuristic ước lượng độ khó, không phải thước đo tuyệt đối. Ứng dụng không đọc đồng hồ trên trang cờ. Khi bắt đầu theo dõi giữa ván, ảnh chỉ cho bố trí quân; bạn phải chọn đúng bên đang tới lượt và quyền nhập thành còn lại.

## Lưu ý quan trọng

- Bộ nhận diện chỉ nhận ảnh vùng bàn cờ được suy ra từ 64 điểm click, không đưa toàn bộ ảnh màn hình vào bộ nhận diện. Vùng chụp bao phủ cả bàn và thêm khoảng đệm xung quanh.

- **Click-to-move:** ứng dụng click ô nguồn rồi click ô đích. Không dùng mouse-down + drag.
- Hiệu chỉnh khi bàn cờ ở đúng kích thước, vị trí, màn hình và hướng bạn sẽ dùng. Nếu di chuyển hoặc thay đổi kích thước bàn cờ/màn hình, cần hiệu chỉnh lại.
- Hai bộ 64 tọa độ theo hướng bàn, hai bộ 32 tọa độ phong cấp theo hướng bàn, bốn vùng đồng hồ (Trắng/Đen × hai hướng) và thời gian tự Tab đều được lưu ngay trong `settings.json`, nạp lại khi mở app; không mất khi thoát app hoặc tắt máy. Xóa thư mục dự án/file settings thì dữ liệu sẽ mất.
- Tên 64 ô là tọa độ cờ vua đại số. Nếu bàn cờ xoay 180 độ, hãy hiệu chỉnh bộ tọa độ riêng cho hướng Đen ở dưới; không dùng lại các điểm của hồ sơ Trắng ở dưới.
- Ảnh tĩnh không cung cấp lịch sử en-passant, nên nước bắt tốt qua đường có thể không được nhận diện nếu bắt đầu đúng vào tình huống đặc biệt đó.
- Nếu nhận diện không chắc chắn hoặc click không làm bàn cờ đổi đúng vị trí, ứng dụng sẽ dừng thay vì click lặp. Riêng lỗi “vị trí mới không khớp đúng một nước hợp lệ” có thể tự khởi động lại một lần sau thời gian Tab bạn cấu hình.
- Nước phong cấp được thực hiện bằng ba click: ô nguồn, ô đích, rồi tọa độ chọn quân. Khóa tọa độ dùng **file của ô phong cấp cuối cùng** × loại quân, không dùng file xuất phát của tốt. Ví dụ tốt b7 ăn sang c8 phong Mã dùng `c_n`; tốt b2 ăn sang a1 phong Xe dùng `a_r`. Mỗi hướng bàn có đủ 32 điểm riêng; nếu thiếu điểm app báo đúng mục và không click sai.
- Hãy thử hiệu chỉnh và thao tác click trên bàn cờ thử nghiệm/offline trước. Chỉ sử dụng hỗ trợ tự động trong môi trường cho phép.
- Ứng dụng dành cho Windows vì dùng global keyboard/mouse listeners.

## Kiểm thử

Trong môi trường đã cài requirements-dev.txt, chạy `python -m pytest -q`. Bộ test kiểm tra vùng chụp từ 64 điểm, đối chiếu hướng bàn bằng màu quân ở tọa độ đã lưu, hai hướng bàn, phong cấp, lấy vùng đồng hồ, nhận diện lượt đầu và đồng bộ chuỗi 1–2 nước khi bỏ lỡ ảnh quét, và phân bổ thời gian Stockfish theo độ khó. CI Windows tự biên dịch source và chạy test sau mỗi lần push.

## Cấu trúc

~~~text
app.py
core/
  board_region.py
  clock_detection.py
  __init__.py
  engine.py
  hotkeys.py
  mouse_clicker.py
  orientation.py
  position_sync.py
  recognition.py
  timing.py
tests/
  test_board_region.py
  test_position_setup.py
  test_promotions.py
  test_orientation_profiles.py
  test_clock_detection.py
  test_position_sync.py
  test_timing.py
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
