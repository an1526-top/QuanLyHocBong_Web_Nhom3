"""Gửi email OTP qua SMTP Gmail, không ghi thông tin bí mật vào source."""
import json
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

SERVICE = "QuanLyHocBong.GmailSMTP"
CONFIG_FILE = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "QuanLyHocBong" / "email_sender.json"


def normalize_credentials(email, password):
    email = (email or "").strip().lower()
    password = "".join((password or "").split())
    if not re.fullmatch(r"[^@\s]+@gmail\.com", email):
        raise ValueError("Email gửi OTP phải là tài khoản Gmail (đuôi @gmail.com).")
    if not re.fullmatch(r"[A-Za-z0-9]{16}", password):
        raise ValueError("Cần mật khẩu ứng dụng Google gồm 16 ký tự, không phải mật khẩu đăng nhập Gmail.")
    return email, password


def get_credentials():
    sender = os.environ.get("SCHOLARSHIP_SMTP_EMAIL")
    password = os.environ.get("SCHOLARSHIP_SMTP_APP_PASSWORD")
    if sender and password:
        return normalize_credentials(sender, password)
    try:
        import keyring
        sender = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))["email"]
        password = keyring.get_password(SERVICE, sender)
        if not password:
            raise ValueError("Chưa lưu mật khẩu ứng dụng.")
        return normalize_credentials(sender, password)
    except Exception as exc:
        raise RuntimeError("Chưa cấu hình Gmail gửi OTP. Hãy chạy CAU_HINH_EMAIL.bat trên máy của quản trị viên.") from exc


def _smtp(sender, password, message=None):
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15,
                              context=ssl.create_default_context()) as server:
            server.login(sender, password)
            if message is not None:
                rejected = server.send_message(message)
                if rejected:
                    raise RuntimeError("Máy chủ email từ chối địa chỉ người nhận.")
    except smtplib.SMTPAuthenticationError as exc:
        raise RuntimeError("Gmail từ chối xác thực. Kiểm tra email gửi và mật khẩu ứng dụng.") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise RuntimeError("Không gửi được email OTP. Kiểm tra kết nối Internet và cấu hình Gmail rồi thử lại.") from exc


def save_credentials(email, password):
    """Kiểm tra kết nối và lưu bí mật trong kho thông tin xác thực của hệ điều hành."""
    import keyring
    sender, secret = normalize_credentials(email, password)
    _smtp(sender, secret)
    keyring.set_password(SERVICE, sender, secret)
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps({"email": sender}, indent=2), encoding="utf-8")


def send_otp_email(recipient, otp):
    # Render Free blocks SMTP; Brevo uses HTTPS.
    if os.getenv("BREVO_API_KEY"):
        import urllib.request
        payload = {"sender": {"email": os.environ["BREVO_SENDER"], "name": "Quan ly hoc bong - Nhom 3"},
                   "to": [{"email": recipient}], "subject": "Ma OTP dat lai mat khau",
                   "textContent": f"Ma OTP cua ban: {otp}. Hieu luc 5 phut. Khong chia se ma nay."}
        request=urllib.request.Request("https://api.brevo.com/v3/smtp/email",
            data=json.dumps(payload).encode(),headers={"api-key":os.environ["BREVO_API_KEY"],"Content-Type":"application/json"},method="POST")
        try:
            with urllib.request.urlopen(request,timeout=15) as response: response.read()
        except Exception as exc:
            raise RuntimeError("Khong gui duoc OTP. Kiem tra cau hinh dich vu email.") from exc
        return
    if not (os.getenv("SCHOLARSHIP_SMTP_EMAIL") and os.getenv("SCHOLARSHIP_SMTP_APP_PASSWORD")):
        raise RuntimeError("Chua cau hinh dich vu gui OTP tren may chu.")
    sender, password = get_credentials()
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = "Mã OTP đặt lại mật khẩu - Hệ thống quản lý học bổng"
    msg.set_content(
        "Xin chào,\n\n"
        f"Mã OTP đặt lại mật khẩu của bạn là: {otp}\n\n"
        "Mã có hiệu lực trong 5 phút, chỉ sử dụng một lần. "
        "Không chia sẻ mã này với bất kỳ ai.\n"
        "Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này.\n\n"
        "Hệ thống quản lý học bổng - Nhóm 3"
    )
    _smtp(sender, password, msg)
