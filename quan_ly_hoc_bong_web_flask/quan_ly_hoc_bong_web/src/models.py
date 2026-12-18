from dataclasses import dataclass, asdict, field

GROUPS = {
    "Học bổng học tập": ("Học bổng xuất sắc", "Khuyến khích học tập"),
    "Học bổng hỗ trợ": ("Hoàn cảnh khó khăn", "Học bổng khẩn cấp"),
    "Học bổng tài năng và nghiên cứu": ("Nghiên cứu khoa học", "Tài năng - năng khiếu", "Thể thao - văn nghệ"),
    "Học bổng phát triển và hợp tác": ("Hỗ trợ nữ sinh ngành STEM", "Trao đổi quốc tế", "Tài trợ doanh nghiệp"),
}

def category_group(category):
    if category in GROUPS:
        return category
    return next((g for g, types in GROUPS.items() if category.casefold() in [t.casefold() for t in types]), list(GROUPS)[-1])



@dataclass
class Scholarship:
    code: str
    name: str
    fund: float
    min_gpa: float
    total_slots: int
    deadline: str                 # YYYY-MM-DD
    category: str = "Khuyến khích học tập"
    min_training_score: int = 0   # Điểm rèn luyện tối thiểu (thang 100)
    is_open: bool = True
    awarded_slots: int = 0
    group: str = ""

    @property
    def available_slots(self):
        return self.total_slots - self.awarded_slots

    @property
    def evidence_details(self):
        """(Tên ngắn, hướng dẫn đầy đủ, yêu cầu có ít nhất một ảnh)."""
        base = "Cần cung cấp minh chứng kết quả học tập và rèn luyện."
        summary = "Kết quả học tập và rèn luyện"
        text = f"{self.name} {self.category}".casefold()
        if self.group == "Học bổng tài năng và nghiên cứu":
            return ("KQ học tập, rèn luyện + ảnh giải thưởng",
                    base + " Kèm ảnh giấy chứng nhận đạt từ giải Khuyến khích trở lên tại cuộc thi cấp khoa trở lên.", True)
        if self.group == "Học bổng hỗ trợ" and ("vượt khó" in text or "hoàn cảnh khó khăn" in text or "hộ nghèo" in text):
            return ("KQ học tập, rèn luyện + ảnh hộ nghèo/cận nghèo",
                    base + " Kèm ảnh giấy chứng nhận hộ nghèo hoặc hộ cận nghèo.", True)
        if self.group == "Học bổng hỗ trợ":
            return ("KQ học tập, rèn luyện + ảnh chứng nhận bệnh viện",
                    base + " Kèm ảnh giấy chứng nhận bệnh hiểm nghèo do bệnh viện cấp cho bạn thân hoặc người trong gia đình.", True)
        if "stem" in text:
            return ("KQ học tập, rèn luyện + ảnh chứng nhận STEM",
                    base + " Kèm ảnh giấy chứng nhận đang theo học ngành STEM.", True)
        return (summary, base, False)

    @property
    def has_special_evidence(self):
        return self.evidence_details[2]

    def calculate_score(self, gpa, training_score):
        """Điểm xét mặc định: GPA 70%, điểm rèn luyện 30%. Thang điểm 100."""
        return float(gpa) * 10 * 0.7 + float(training_score) * 0.3

    def to_dict(self):
        return asdict(self)


@dataclass
class TalentScholarship(Scholarship):
    """Học bổng tài năng: cân bằng thành tích học tập và rèn luyện (50/50)."""

    def calculate_score(self, gpa, training_score):
        return float(gpa) * 10 * 0.5 + float(training_score) * 0.5


def scholarship_from_dict(data):
    """Tạo đúng lớp học bổng từ dữ liệu JSON, vẫn tương thích dữ liệu cũ."""
    values = {**{"min_training_score": 0}, **data}
    values["group"] = values.get("group") if values.get("group") in GROUPS else category_group(values.get("category", ""))
    category = str(values.get("category", "")).strip().lower()
    talent_categories = ("tài năng", "năng khiếu", "thể thao", "văn nghệ")
    cls = TalentScholarship if any(word in category for word in talent_categories) else Scholarship
    return cls(**values)


@dataclass
class Application:
    application_id: str
    student_id: str
    student_name: str
    gpa: float
    scholarship_code: str
    training_score: int = 0
    status: str = "Chờ duyệt"    # Chờ duyệt / Đã duyệt / Từ chối
    submitted_at: str = ""
    email: str = ""
    class_name: str = ""
    major: str = ""
    evidence_path: str = ""
    evidence_paths: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.evidence_paths and self.evidence_path:
            self.evidence_paths = [self.evidence_path]
        if self.evidence_paths:
            self.evidence_path = self.evidence_paths[0]

    def to_dict(self):
        return asdict(self)
