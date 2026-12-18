from datetime import date, datetime
from uuid import uuid4
import csv
import math
import shutil
import re
from pathlib import Path

from . import storage
from .validation import validate_student_id
from .models import Scholarship, Application, scholarship_from_dict, GROUPS, category_group


class BusinessError(Exception):
    pass


class ScholarshipService:
    def __init__(self):
        self.scholarships = [
            scholarship_from_dict(x) for x in storage.load_scholarships()
        ]
        self.applications = [
            Application(**{**{"training_score": 0, "email": "", "class_name": "", "major": "", "evidence_path": ""}, **x})
            for x in storage.load_applications()
        ]

    def _save_scholarships(self):
        storage.save_scholarships([x.to_dict() for x in self.scholarships])

    def _save_applications(self):
        storage.save_applications([x.to_dict() for x in self.applications])

    def add_scholarship(self, code, name, fund, min_gpa, slots, deadline, category=None, min_training_score=0, group=None):
        if any(s.code.lower() == code.lower() for s in self.scholarships):
            raise BusinessError("Mã học bổng đã tồn tại.")
        self._validate_scholarship(fund, min_gpa, slots, deadline, min_training_score)
        category, group = self.normalize_category(category or group or next(iter(GROUPS)), group)
        item = scholarship_from_dict({
            "code": code, "name": name, "fund": fund, "min_gpa": min_gpa,
            "total_slots": slots, "deadline": deadline, "category": category,
            "min_training_score": int(min_training_score), "is_open": True,
            "awarded_slots": 0, "group": group,
        })
        self.scholarships.append(item)
        self._save_scholarships()
        return item

    @staticmethod
    def _validate_scholarship(fund, min_gpa, slots, deadline, min_training_score=0):
        if not math.isfinite(fund) or fund <= 0:
            raise BusinessError("Giá trị học bổng phải lớn hơn 0.")
        if not 0 <= min_gpa <= 10:
            raise BusinessError("GPA phải nằm trong khoảng 0 đến 10.")
        if not 0 <= min_training_score <= 100:
            raise BusinessError("Điểm rèn luyện phải nằm trong khoảng 0 đến 100.")
        if slots <= 0:
            raise BusinessError("Số suất phải lớn hơn 0.")
        try:
            date.fromisoformat(deadline)
        except ValueError:
            raise BusinessError("Hạn nộp phải đúng định dạng YYYY-MM-DD.")

    def update_scholarship(self, code, name=None, fund=None, min_gpa=None,
                           slots=None, deadline=None, category=None, min_training_score=None, group=None):
        s = self.get_scholarship(code)
        new_fund = s.fund if fund is None else fund
        new_gpa = s.min_gpa if min_gpa is None else min_gpa
        new_drl = s.min_training_score if min_training_score is None else int(min_training_score)
        new_slots = s.total_slots if slots is None else slots
        new_deadline = s.deadline if deadline is None else deadline
        self._validate_scholarship(new_fund, new_gpa, new_slots, new_deadline, new_drl)
        if new_slots < s.awarded_slots:
            raise BusinessError("Số suất mới không được thấp hơn số suất đã duyệt.")
        if category is None and group is not None and group != s.group:
            new_category, new_group = self.normalize_category(group, group, exclude=s)
        else:
            new_category, new_group = self.normalize_category(category if category is not None else s.category, group or (s.group if category is None or category == s.category else None), exclude=s)
        if name is not None:
            s.name = name
        s.fund, s.min_gpa, s.min_training_score = new_fund, new_gpa, new_drl
        s.total_slots, s.deadline = new_slots, new_deadline
        s.category, s.group = new_category, new_group
        updated = scholarship_from_dict(s.to_dict())
        self.scholarships[self.scholarships.index(s)] = updated
        self._save_scholarships()
        return updated

    def normalize_category(self, category, group=None, exclude=None):
        category = category.strip()
        if not category:
            raise BusinessError("Vui lòng nhập loại học bổng.")
        if category in GROUPS:
            if group is not None and group != category:
                raise BusinessError("Nhóm học bổng không hợp lệ.")
            return category, category
        known = [(t, g) for g, types in GROUPS.items() for t in types]
        known += [(s.category, s.group) for s in self.scholarships if s is not exclude]
        match = next(((t, g) for t, g in known if t.casefold() == category.casefold()), None)
        if match:
            if group and group != match[1]:
                raise BusinessError("Loại học bổng đã thuộc nhóm khác.")
            return match
        group = group or category_group(category)
        if group not in GROUPS:
            raise BusinessError("Nhóm học bổng không hợp lệ.")
        return category, group

    def approved_count(self, scholarship_code):
        """Số hồ sơ đã duyệt của đúng mã học bổng."""
        return sum(1 for a in self.applications
                   if a.scholarship_code.casefold() == scholarship_code.casefold()
                   and a.status == "Đã duyệt")

    def total_budget(self, scholarship_code):
        s = self.get_scholarship(scholarship_code)
        return s.fund * s.total_slots

    def available_budget(self, scholarship_code):
        """Ngân sách hiện hành trừ giá trị các hồ sơ đã duyệt."""
        s = self.get_scholarship(scholarship_code)
        return self.total_budget(s.code) - s.fund * self.approved_count(s.code)

    def classification_rows(self):
        """Mỗi học bổng một dòng, không gộp các học bổng khác nhau."""
        items = sorted(self.scholarships, key=lambda s: (list(GROUPS).index(s.group), s.name.casefold(), s.code))
        return [(s.group, s.name, f"{self.approved_count(s.code)}/{s.total_slots}",
                 f">= {s.min_gpa:.2f}", f">= {s.min_training_score} điểm",
                 f"{self.total_budget(s.code):,.0f} VNĐ".replace(",", "."),
                 f"{self.available_budget(s.code):,.0f} VNĐ".replace(",", ".")) for s in items]

    def get_scholarship(self, code):
        for s in self.scholarships:
            if s.code.lower() == code.lower():
                return s
        raise BusinessError("Không tìm thấy học bổng.")

    def toggle_scholarship(self, code):
        s = self.get_scholarship(code)
        s.is_open = not s.is_open
        self._save_scholarships()
        return s

    def delete_scholarship(self, code):
        s = self.get_scholarship(code)
        if any(a.scholarship_code.lower() == s.code.lower() for a in self.applications):
            raise BusinessError("Không thể xóa học bổng đã có hồ sơ. Bạn có thể đóng học bổng thay thế.")
        self.scholarships.remove(s)
        self._save_scholarships()

    def list_scholarships(self):
        return self.scholarships

    def eligible_scholarships(self, gpa, training_score=None):
        today = date.today()
        res = []
        for s in self.scholarships:
            if not (s.is_open and s.available_slots > 0 and date.fromisoformat(s.deadline) >= today):
                continue
            if gpa < s.min_gpa:
                continue
            if training_score is not None and training_score < s.min_training_score:
                continue
            res.append(s)
        return res

    def submit_application(
        self,
        student_id,
        student_name,
        gpa,
        scholarship_code,
        training_score=100,
        email="",
        class_name="",
        major="",
        evidence_path="",
        evidence_paths=None,
    ):
        try:
            student_id = validate_student_id(student_id)
        except ValueError as exc:
            raise BusinessError(str(exc)) from exc
        if not student_name.strip():
            raise BusinessError("Họ tên không được để trống.")
        if not 0 <= gpa <= 10:
            raise BusinessError("GPA phải nằm trong khoảng 0 đến 10.")
        if not 0 <= training_score <= 100:
            raise BusinessError("Điểm rèn luyện phải nằm trong khoảng 0 đến 100.")
        clean_email = email.strip()
        if clean_email and not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", clean_email):
            raise BusinessError("Email không đúng định dạng.")

        s = self.get_scholarship(scholarship_code)
        if not s.is_open:
            raise BusinessError("Học bổng hiện đang đóng.")
        if date.fromisoformat(s.deadline) < date.today():
            raise BusinessError("Đã hết hạn nộp hồ sơ.")
        if s.available_slots <= 0:
            raise BusinessError("Học bổng đã hết suất.")
        if gpa < s.min_gpa:
            raise BusinessError(f"GPA chưa đạt yêu cầu tối thiểu ({s.min_gpa:.2f}).")
        if training_score < s.min_training_score:
            raise BusinessError(f"Điểm rèn luyện chưa đạt yêu cầu tối thiểu ({s.min_training_score} điểm).")

        duplicate = any(
            a.student_id.lower() == student_id.lower()
            and a.scholarship_code.lower() == scholarship_code.lower()
            and a.status != "Từ chối"
            for a in self.applications
        )
        if duplicate:
            raise BusinessError("Bạn đã có hồ sơ cho học bổng này.")

        proofs = evidence_paths if evidence_paths is not None else evidence_path
        if isinstance(proofs, (str, Path)):
            proofs = [proofs] if str(proofs).strip() else []
        else:
            proofs = list(proofs or [])
        if s.evidence_details[2] and not any(
                Path(proof).suffix.lower() in (".png", ".jpg", ".jpeg") for proof in proofs):
            raise BusinessError(s.evidence_details[1] + " Vui lòng đính kèm ít nhất một ảnh PNG/JPG/JPEG.")
        stored_paths = self.store_evidences(proofs)
        app = Application(
            application_id=uuid4().hex[:8].upper(),
            student_id=student_id.strip(),
            student_name=student_name.strip(),
            gpa=float(gpa),
            scholarship_code=s.code,
            training_score=int(training_score),
            status="Chờ duyệt",
            submitted_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            email=clean_email,
            class_name=class_name.strip(),
            major=major.strip(),
            evidence_path=stored_paths[0],
            evidence_paths=stored_paths,
        )
        self.applications.append(app)
        self._save_applications()
        return app

    @staticmethod
    def store_evidences(values):
        if isinstance(values, (str, Path)):
            values = [values] if str(values).strip() else []
        if not values:
            raise BusinessError("Vui lòng đính kèm ít nhất một minh chứng trước khi gửi hồ sơ.")
        sources = []
        try:
            for value in values:
                if not str(value).strip():
                    raise BusinessError("Đường dẫn minh chứng không được để trống.")
                source = Path(value).expanduser()
                if not source.is_absolute():
                    source = storage.DATA_DIR.parent / source
                source = source.resolve()
                if not source.is_file():
                    raise BusinessError(f"Không tìm thấy tệp minh chứng: {source.name}")
                if source.suffix.lower() not in (".pdf", ".png", ".jpg", ".jpeg"):
                    raise BusinessError("Minh chứng phải là PDF, PNG hoặc JPG/JPEG.")
                if source.stat().st_size == 0:
                    raise BusinessError(f"Tệp minh chứng rỗng: {source.name}")
                if source not in sources:
                    sources.append(source)
        except OSError as exc:
            raise BusinessError(f"Không thể đọc minh chứng: {exc}") from exc
        result = []
        for source in sources:
            name = uuid4().hex + "_" + source.name
            storage.save_evidence(name, source.read_bytes())
            result.append("data/evidence/" + name)
        return result

    @staticmethod
    def store_evidence(value):
        return ScholarshipService.store_evidences(value)[0]

    def student_applications(self, student_id):
        return [a for a in self.applications if a.student_id.lower() == student_id.lower()]

    def cancel_application(self, application_id, student_id):
        for a in self.applications:
            if a.application_id == application_id and a.student_id.lower() == student_id.lower():
                if a.status != "Chờ duyệt":
                    raise BusinessError("Chỉ được hủy hồ sơ đang Chờ duyệt.")
                for proof in a.evidence_paths:
                    storage.delete_evidence(Path(proof).name)
                self.applications.remove(a)
                self._save_applications()
                return
        raise BusinessError("Không tìm thấy hồ sơ phù hợp.")

    def application_score(self, application):
        """Tính điểm xét theo phương thức của loại học bổng tương ứng."""
        scholarship = self.get_scholarship(application.scholarship_code)
        return scholarship.calculate_score(application.gpa, application.training_score)

    def list_applications(self, scholarship_code=None, status=None):
        result = self.applications
        if scholarship_code:
            result = [a for a in result if a.scholarship_code.lower() == scholarship_code.lower()]
        if status:
            result = [a for a in result if a.status == status]
        # Xếp hạng theo điểm xét trọng số; nếu bằng điểm thì ưu tiên GPA rồi ĐRL.
        return sorted(
            result,
            key=lambda a: (self.application_score(a), a.gpa, a.training_score),
            reverse=True,
        )

    def application_eligibility(self, application):
        """Trả về (bool, lý do) theo tiêu chí học bổng đã khai báo."""
        scholarship = self.get_scholarship(application.scholarship_code)
        reasons = []
        if application.gpa < scholarship.min_gpa:
            reasons.append(f"GPA dưới {scholarship.min_gpa:.2f}")
        if application.training_score < scholarship.min_training_score:
            reasons.append(f"ĐRL dưới {scholarship.min_training_score}")
        return (not reasons, "; ".join(reasons) if reasons else "Đạt tiêu chí")

    def filter_applications(self, scholarship_code=None, status=None, eligibility=None):
        rows = self.list_applications(scholarship_code, status)
        if eligibility in ("Đủ điều kiện", "Không đủ điều kiện"):
            expected = eligibility == "Đủ điều kiện"
            rows = [a for a in rows if self.application_eligibility(a)[0] == expected]
        return rows

    def review_application(self, application_id, approve):
        app = next((a for a in self.applications if a.application_id == application_id), None)
        if app is None:
            raise BusinessError("Không tìm thấy hồ sơ.")
        if app.status != "Chờ duyệt":
            raise BusinessError("Hồ sơ này đã được xử lý.")
        if approve:
            s = self.get_scholarship(app.scholarship_code)
            if not s.is_open:
                raise BusinessError("Đợt học bổng đang đóng, không thể duyệt.")
            if s.available_slots <= 0:
                raise BusinessError("Đã hết suất học bổng.")
            if date.fromisoformat(s.deadline) < date.today():
                raise BusinessError("Học bổng đã hết hạn.")
            if not self.application_eligibility(app)[0]:
                raise BusinessError("Hồ sơ chưa đạt điều kiện xét duyệt.")
            s.awarded_slots += 1
            app.status = "Đã duyệt"
            self._save_scholarships()
        else:
            app.status = "Từ chối"
        self._save_applications()
        return app

    def approve_by_ranking(self, scholarship_code):
        s = self.get_scholarship(scholarship_code)
        if not s.is_open:
            raise BusinessError("Đợt học bổng đang đóng, không thể duyệt.")
        if date.fromisoformat(s.deadline) < date.today():
            raise BusinessError("Học bổng đã hết hạn.")

        pending = self.list_applications(scholarship_code, "Chờ duyệt")
        if not pending:
            raise BusinessError("Không có hồ sơ chờ duyệt.")
        if s.available_slots <= 0:
            raise BusinessError("Đã đủ số lượng suất học bổng, tự động ngắt xét duyệt.")

        approved = []
        # Duyệt theo điểm xét trọng số từ cao xuống thấp và ngắt khi đủ số lượng.
        for app in pending:
            if s.awarded_slots >= s.total_slots or s.available_slots <= 0:
                break
            if app.gpa < s.min_gpa or app.training_score < s.min_training_score:
                app.status = "Từ chối"
                continue
            app.status = "Đã duyệt"
            s.awarded_slots += 1
            approved.append(app)

        if not approved and s.available_slots <= 0:
            raise BusinessError("Đã đủ số lượng suất học bổng, tự động ngắt xét duyệt.")

        self._save_scholarships()
        self._save_applications()
        return approved

    def statistics(self):
        counts = {"Chờ duyệt": 0, "Đã duyệt": 0, "Từ chối": 0}
        for a in self.applications:
            counts[a.status] = counts.get(a.status, 0) + 1
        total_cost = sum(
            self.get_scholarship(a.scholarship_code).fund
            for a in self.applications
            if a.status == "Đã duyệt"
        )
        return counts, total_cost

    def export_approved_csv(self, output_path="danh_sach_trung_tuyen.csv"):
        rows = [a for a in self.applications if a.status == "Đã duyệt"]
        path = Path(output_path)
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["Mã hồ sơ", "MSSV", "Họ tên", "Email", "Lớp", "Ngành học", "GPA", "Điểm rèn luyện", "Mã học bổng", "Trạng thái", "Đường dẫn minh chứng"])
            def literal(value):
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
                    return "\x27" + value
                return value
            for a in rows:
                writer.writerow(map(literal, [
                    a.application_id,
                    a.student_id,
                    a.student_name,
                    a.email,
                    a.class_name,
                    a.major,
                    a.gpa,
                    a.training_score,
                    a.scholarship_code,
                    a.status,
                    "; ".join(a.evidence_paths),
                ]))
        return path.resolve()
