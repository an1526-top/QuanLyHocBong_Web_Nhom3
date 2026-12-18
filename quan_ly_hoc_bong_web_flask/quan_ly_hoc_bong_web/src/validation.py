"""Kiểm tra dữ liệu đầu vào dùng chung cho đăng ký tài khoản và hồ sơ."""
import re


def validate_student_id(value):
    student_id = (value or "").strip()
    if not re.fullmatch(r"SV[0-9]{3}", student_id):
        raise ValueError("MSSV phải gồm 5 ký tự: SV viết hoa và 3 chữ số (ví dụ: SV001).")
    return student_id
