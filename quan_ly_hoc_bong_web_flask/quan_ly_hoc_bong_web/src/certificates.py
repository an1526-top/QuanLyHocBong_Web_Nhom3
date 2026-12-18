"""Chứng nhận hồ sơ đã duyệt, ảnh và QR chia sẻ nội bộ."""
from datetime import date
from io import BytesIO
from pathlib import Path
import struct
import zlib
import hashlib
from . import storage
from .services import BusinessError
from .vendor import qrencoder as qr


def issue_certificate(service, application_id, student_id):
    """Chỉ cấp cho chủ hồ sơ đã duyệt; cấp lại giữ nguyên mã và ngày cấp."""
    app = next((a for a in service.student_applications(student_id)
                if a.application_id == application_id), None)
    if app is None or app.status != "Đã duyệt":
        raise BusinessError("Chỉ cấp giấy chứng nhận cho hồ sơ đã duyệt của bạn.")
    path = storage.DATA_DIR / "certificates.json"
    rows = storage._read(path)
    for c in rows:
        if c["application_id"] == app.application_id and c["student_id"].casefold() == app.student_id.casefold():
            return c
    sch = service.get_scholarship(app.scholarship_code)
    key = f"{app.student_id.casefold()}:{app.application_id}"
    record = {
        "certificate_id": "GCN-" + hashlib.sha256(key.encode()).hexdigest()[:12].upper(),
        "application_id": app.application_id,
        "student_id": app.student_id,
        "student_name": app.student_name,
        "class_name": app.class_name,
        "scholarship_code": sch.code,
        "scholarship_name": sch.name,
        "group": sch.group,
        "fund": sch.fund,
        "issued_date": date.today().isoformat(),
    }
    rows.append(record)
    storage._write(path, rows)
    return record


def money(record):
    return f"{record['fund']:,.0f}".replace(",", ".") + " VNĐ"


def display_date(record):
    return date.fromisoformat(record['issued_date']).strftime("%d/%m/%Y")


def qr_text(record):
    return "\n".join((
        "GIẤY CHỨNG NHẬN ĐẠT HỌC BỔNG",
        "Hệ thống quản lý học bổng - Nhóm 3 (đồ án)",
        f"Mã chứng nhận: {record['certificate_id']}",
        f"Họ tên: {record['student_name']}",
        f"MSSV: {record['student_id']}",
        f"Học bổng: {record['scholarship_name']}",
        f"Mã học bổng: {record['scholarship_code']}",
        f"Giá trị: {money(record)}",
        f"Mã hồ sơ: {record['application_id']}",
        f"Ngày cấp: {display_date(record)}",
        "Kết quả: Đã duyệt",
    ))


def qr_matrix(record_or_url):
    class UTF8ECI(qr.QRECI):
        # Include the ECI designator in the automatic version calculation.
        @property
        def bitlength(self):
            return 8

    code = qr.QRCode(None, qr.QRErrorCorrectLevel.M)
    code.addData(UTF8ECI(26))  # UTF-8 cho nội dung tiếng Việt.
    code.addData(qr.QR8bitByte(record_or_url if isinstance(record_or_url, str) else qr_text(record_or_url)))
    try:
        code.make()
    except Exception as exc:
        raise ValueError("Không thể tạo mã QR; thông tin chứng nhận quá dài hoặc không hợp lệ.") from exc
    return code.modules


def qr_png(matrix, scale=5, border=4):
    """Tạo ảnh PNG đơn sắc từ ma trận QR bằng thư viện chuẩn Python."""
    width = (len(matrix) + border * 2) * scale
    white = bytes([255]) * width
    rows = [b"\x00" + white] * (border * scale)
    for row in matrix:
        scan = (b"\xff" * (border * scale) +
                b"".join((b"\x00" if bit else b"\xff") * scale for bit in row) +
                b"\xff" * (border * scale))
        rows.extend([b"\x00" + scan] * scale)
    rows.extend([b"\x00" + white] * (border * scale))
    def chunk(kind, content):
        return (struct.pack(">I", len(content)) + kind + content +
                struct.pack(">I", zlib.crc32(kind + content) & 0xffffffff))
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 0, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def certificate_image(record, share_url=None):
    """Vẽ chứng nhận PNG động, dùng font Unicode đi kèm ứng dụng."""
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1600, 1120
    im = Image.new("RGB", (W, H), "#f9fbff")
    d = ImageDraw.Draw(im)
    navy, blue, gold = "#102e59", "#145ca9", "#dbad42"
    fonts = Path(__file__).resolve().parent / "fonts"

    def font(size, face="DejaVuSans.ttf"):
        return ImageFont.truetype(str(fonts / face), size)

    def centered(text, y, size, face="DejaVuSans.ttf", color=navy, maxwidth=1310):
        text = str(text)
        f = font(size, face)
        while d.textlength(text, font=f) > maxwidth and size > 16:
            size -= 1
            f = font(size, face)
        if d.textlength(text, font=f) > maxwidth:
            raise ValueError("Thông tin quá dài để hiển thị trên giấy chứng nhận.")
        d.text((W/2, y), text, font=f, fill=color, anchor="mt")

    def curve(points, n=180):
        p0,p1,p2,p3 = points
        return [tuple(round((1-t)**3*p0[j] + 3*(1-t)**2*t*p1[j] +
                            3*(1-t)*t*t*p2[j]+t**3*p3[j]) for j in (0,1))
                for t in (i/n for i in range(n+1))]

    def top_wave(points, color):
        d.polygon([(0,0),(W,0)]+list(reversed(curve(points))), fill=color)

    def bottom_wave(points, color):
        d.polygon(curve(points)+[(W,H),(0,H)], fill=color)

    # Nền trắng và viền đôi, họa tiết sóng xanh/vàng được tạo riêng.
    d.rounded_rectangle((51, 52, W-51, H-52), radius=20, outline="#d6e1ec", width=3)
    d.rounded_rectangle((65, 66, W-65, H-66), radius=17, outline="#ded1a4", width=2)
    top_wave(((0,195),(510,280),(820,-115),(1600,230)), "#c99931")
    top_wave(((0,179),(510,264),(820,-131),(1600,214)), "#f4d56b")
    top_wave(((0,154),(515,240),(820,-155),(1600,188)), "#155bb2")
    top_wave(((0,115),(600,215),(970,-145),(1600,117)), "#0d3e87")
    top_wave(((0,45),(450,168),(1050,-145),(1600,49)), "#166ac2")
    bottom_wave(((0,805),(420,1165),(1120,1190),(1600,815)), "#c49530")
    bottom_wave(((0,825),(420,1185),(1120,1210),(1600,835)), "#f3d16b")
    bottom_wave(((0,850),(420,1210),(1120,1235),(1600,860)), "#1766bf")
    bottom_wave(((0,945),(490,1180),(1120,1225),(1600,914)), "#0c428e")

    centered("TRƯỜNG ĐẠI HỌC CÔNG THƯƠNG TP.HCM", 214, 35, "DejaVuSans-Bold.ttf")
    centered("GIẤY CHỨNG NHẬN", 274, 84, "DejaVuSans-Bold.ttf")
    centered("ĐẠT HỌC BỔNG", 376, 39, "DejaVuSans-Bold.ttf", "#a77923")
    centered("Chứng nhận sinh viên", 445, 27, color="#506987")
    centered(record["student_name"], 486, 77, "DejaVuSerif-Italic.ttf", maxwidth=1200)
    d.line((250, 583, 1350, 583), fill=gold, width=2)
    student_line = "MSSV: " + record["student_id"]
    if record.get("class_name"):
        student_line += "  •  Lớp: " + record["class_name"]
    centered(student_line, 605, 31, "DejaVuSans-Bold.ttf")
    centered("Được nhận học bổng", 658, 31)
    centered(record["scholarship_name"], 705, 42, "DejaVuSans-Bold.ttf", maxwidth=1250)
    centered("Giá trị học bổng: " + money(record), 768, 34, "DejaVuSans-Bold.ttf")

    # Footer nằm trong vùng trắng; không giả chữ ký, con dấu hay logo trường.
    d.text((265, 850), "Mã chứng nhận: " + record["certificate_id"], font=font(24), fill=navy)
    d.text((265, 885), "Mã hồ sơ: " + record["application_id"], font=font(24), fill=navy)
    d.text((265, 920), "TP.HCM, " + display_date(record), font=font(24), fill=navy)
    centered("BẢN MÔ PHỎNG ĐỒ ÁN • KHÔNG PHẢI VĂN BẢN CHÍNH THỨC", 987, 18,
             "DejaVuSans-Bold.ttf", "#64748b", maxwidth=1000)
    return im


def certificate_png(record, share_url=None):
    im = certificate_image(record, share_url)
    output = BytesIO()
    im.save(output, format="PNG", optimize=True)
    return output.getvalue()


def export_pdf(record, path, share_url=None):
    """Xuất PDF ngang A4 với đúng mẫu ảnh chứng nhận."""
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    w, h = landscape(A4)
    png = certificate_png(record, share_url)
    c = canvas.Canvas(str(path), pagesize=(w, h))
    c.setTitle("Giấy chứng nhận đạt học bổng")
    img_h = w * 1120 / 1600
    c.drawImage(ImageReader(BytesIO(png)), 0, (h-img_h)/2, w, img_h)
    c.showPage()
    c.save()
