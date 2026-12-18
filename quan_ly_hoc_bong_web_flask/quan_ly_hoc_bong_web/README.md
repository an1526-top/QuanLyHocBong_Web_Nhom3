# Hệ thống quản lý học bổng — Nhóm 3 (bản Web)
Đồ án học tập HUIT, không phải hệ thống chính thức. Phiên bản web độc lập với bản Tkinter/EXE. Không sử dụng dữ liệu thật hoặc giấy tờ nhạy cảm để chạy thử công khai.

## 1. Chạy trên Windows
Giải nén ZIP, mở đúng thư mục có app.py trong VS Code. Mở Terminal PowerShell:
```powershell
python -m pip install -r requirements.txt
$env:ADMIN_PASSWORD = Read-Host "Dat mat khau admin (it nhat 12 ky tu)"
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
python app.py
```
Truy cập http://127.0.0.1:5000. Đăng nhập Admin bằng mật khẩu vừa chọn. Sinh viên tự đăng ký MSSV SV001, SV002... SQLite được tạo trong data/ (không đưa lên GitHub). Tài khoản/hồ sơ bắt đầu trống; danh mục 10 học bổng từ bản desktop, số suất đã cấp = 0. Nếu đóng Terminal, lần chạy mới cần nhập lại hai biến; tạo SECRET_KEY mới sẽ đăng xuất các phiên hiện có. Khi không đặt ADMIN_PASSWORD, đăng nhập Admin bị vô hiệu hóa.
Để kiểm thử tự động: `python -m unittest discover -s tests -v` (trong Terminal mới không có DATABASE_URL). Kiểm thử OTP giả lập chỉ trong tests, không có mã OTP demo trên web.

## 2. Tải lên repository RIÊNG
Trên GitHub tạo repository mới, ví dụ quan-ly-hoc-bong-web. Giữ repository Python desktop cũ nguyên vẹn.
Giải nén, tải NỘI DUNG bên trong thư mục quan_ly_hoc_bong_web lên GitHub, giữ cấu trúc app.py, requirements.txt, src/, templates/, static/, tests/, README.md, .gitignore.
Không tải data/, .venv/, __pycache__/, mật khẩu hoặc .env. File src/seed.json chỉ chứa danh mục học bổng.
Nút Tải bản Windows dẫn đến trang Releases của repository desktop cũ. Có thể thay bằng DOWNLOAD_URL.

## 3. Render
1. Dashboard -> New -> Postgres. Chọn Singapore (nếu web cũng Singapore), Free để demo nếu còn khả dụng. Render Postgres Free hết hạn sau 30 ngày, cần backup trước khi hết hạn; không phải lưu trữ miễn phí vĩnh viễn. Khi database sẵn sàng, mở Connect, sao chép Internal Database URL, giữ bí mật.
2. Quay lại tab New Web Service đang mở. Nếu đang chọn repository desktop, Cancel và tạo New Web Service, chọn repository WEB mới. 
3. Language Python 3; Branch main; Region cùng vùng DB; Root Directory để trống nếu app.py tại root.
4. Build Command: pip install -r requirements.txt
5. Start Command: gunicorn --workers 1 --threads 1 --timeout 60 --bind 0.0.0.0:$PORT app:app
6. Instance Type: Free nếu chỉ demo.
7. Environment Variables:
   - DATABASE_URL = Internal Database URL
   - SECRET_KEY = nhấn Generate (khóa ngẫu nhiên)
   - ADMIN_PASSWORD = tự đặt mật khẩu mạnh ít nhất 12 ký tự, không dùng Admin123
   - DOWNLOAD_URL = tùy chọn, URL Releases hoặc link tải xuống bản EXE; mặc định link repo desktop của nhóm
   - BREVO_API_KEY và BREVO_SENDER = nếu sử dụng gửi OTP qua Brevo HTTPS API (xem mục 4)
8. Advanced: Health Check Path /health nếu có; giữ mặc định phần còn lại.
9. Deploy web service. Khi trạng thái Live, dùng link onrender.com để đăng nhập. Lần đầu cold start có thể lâu hơn.
Cơ sở dữ liệu lưu documents JSON và tệp ảnh/PDF dưới dạng blob trong PostgreSQL; không dựa vào filesystem tạm của Render. Một worker, một thread để giữ phiên OTP trong bộ nhớ và giảm tranh chấp. SQLite chỉ được sử dụng khi chạy local. Bản Render yêu cầu 3 biến bắt buộc phía trên.

## 4. OTP thật
Render Free chặn SMTP 465/587. Để gửi email thực tế trên bản free, tạo tài khoản Brevo và xác minh sender theo yêu cầu của dịch vụ, tạo API key, điền BREVO_API_KEY và BREVO_SENDER (địa chỉ gửi đã được xác minh) vào Environment Variables; redeploy. Email người nhận là email đã đăng ký. Xem https://developers.brevo.com/reference/send-transac-email.
Nếu chạy local hoặc hosting cho phép SMTP, đặt SCHOLARSHIP_SMTP_EMAIL và SCHOLARSHIP_SMTP_APP_PASSWORD (mật khẩu ứng dụng Google 16 ký tự); không ghi chúng vào code/GitHub. Nếu chưa cấu hình, OTP sẽ báo chưa cấu hình, không hiển thị hoặc tạo mã demo cho sinh viên.
OTP 6 chữ số, 5 phút, dùng một lần, tối đa 5 lần nhập sai, gửi lại sau 60 giây. OTP có thể mất khi máy chủ restart. OTP thực tế cần thử sau cấu hình nhà cung cấp.
## 5. Chức năng
- Trang chủ, tải bản EXE, đăng nhập/đăng ký, khôi phục OTP, đổi mật khẩu.
- Sinh viên xem/lọc học bổng theo nhóm, GPA/ĐRL, đăng ký kèm nhiều PNG/JPG/PDF, theo dõi/hủy hồ sơ chờ duyệt, thông báo.
- Quản trị thêm/sửa/xóa nếu chưa có hồ sơ, đóng/mở học bổng, lọc và duyệt/từ chối, duyệt theo điểm, tổng quan, phân loại, tổng ngân sách, số suất đã cấp/tổng, ngân sách còn lại, xuất CSV.
- Hồ sơ đạt học bổng được cấp giấy chứng nhận ảnh PNG, tải ảnh, tạo QR liên kết có hiệu lực 15 phút (bất kỳ người nào có link đều có thể xem; không chia sẻ công khai hồ sơ thật). Không có QR in trên chứng nhận.
- Giao diện responsive, kiểm tra quyền truy cập hồ sơ và minh chứng, CSRF, phân quyền. Đây là bản demo, chưa phải hệ thống production; cần chính sách bảo mật, kiểm thử tải, lưu trữ/backup, xác minh email sở hữu, giám sát và đánh giá bảo mật trước khi sử dụng dữ liệu thật.
- Bản Desktop và Web không đồng bộ tài khoản/hồ sơ, không ảnh hưởng nhau.
## 6. Cấu trúc
app.py: route, phân quyền, form, QR; src/models.py và services.py: nghiệp vụ cũ; src/storage.py: adapter SQLite/Postgres; src/auth.py: xác thực; src/email_sender.py: Gmail hoặc Brevo; src/certificates.py, src/fonts/, src/vendor/: tạo chứng nhận; templates/page.html, static/style.css: giao diện; tests/test_web.py: kiểm thử luồng nghiệp vụ.
