"""
Bộ test tự động riêng cho Finding 202416587-DR01-04-01 (DR01-04).

Kiểm chứng 2 vấn đề tiếp nhận hệ thống từ mã nguồn:
  1. README.md hướng dẫn dựng Docker bằng `docker compose up -d --build` nhưng thiếu
     hướng dẫn biến môi trường MYSQL_PORT / BACKEND_PORT (dù docker-compose.yml đã hỗ trợ).
  2. database/db/init/03-seed-demo.sql ấn định cứng mốc TOPIC_REGISTRATION (06/12-20/12/2026)
     nên tài khoản mẫu quan.lm234906@sis.demo.edu.vn bị chặn đăng ký sau 20/12/2026, đồng thời
     README.md chỉ nhắc dời mốc TOPIC_PROPOSAL mà thiếu hướng dẫn dời mốc TOPIC_REGISTRATION.

Cách chạy (chỉ dùng Python stdlib, không cần cài thêm thư viện):
  - Trước sửa (Before - trên bản gốc commit 38584e3, cổng 8000):
      $env:DR01_REPO="d:\\He-thong-quan-ly-do-an"
      $env:DR01_BASE_URL="http://127.0.0.1:8000"
      python -m unittest tests/test_dr01.py -v
  - Sau sửa (After - trên bản fork fix, cổng 8001):
      $env:DR01_REPO="d:\\He-thong-quan-ly-do-an-fix"
      $env:DR01_BASE_URL="http://127.0.0.1:8001"
      python -m unittest tests/test_dr01.py -v
"""
from datetime import date, datetime
import json
import os
from pathlib import Path
import re
import unittest
import urllib.error
import urllib.request

DEFAULT_REPO = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(os.environ.get("DR01_REPO", str(DEFAULT_REPO))).resolve()
BASE_URL = os.environ.get("DR01_BASE_URL", "http://127.0.0.1:8001").rstrip("/")

DEMO_STUDENT_EMAIL = "quan.lm234906@sis.demo.edu.vn"
DEMO_STAFF_EMAIL = "ha.nguyen@demo.edu.vn"
DEMO_PASSWORD = "Password@123"


def http_json(method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict | list]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        method=method,
        headers=headers,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"raw": raw}
        return err.code, payload


def login(email: str, password: str = DEMO_PASSWORD) -> str:
    code, data = http_json("POST", "/api/auth/login", {"email": email, "password": password})
    if code != 200 or not isinstance(data, dict) or "access_token" not in data:
        raise AssertionError(f"Đăng nhập thất bại cho {email} tại {BASE_URL}: HTTP {code} - {data}")
    return data["access_token"]


class DR01OnboardingTests(unittest.TestCase):
    """Kiểm chứng tự động (tĩnh + live API, không làm bẩn DB) cho Finding 202416587-DR01-04-01."""

    def test_01_readme_documents_docker_port_overrides(self):
        """TC-DR01-01: README.md phải hướng dẫn đổi MYSQL_PORT và BACKEND_PORT như docker-compose.yml."""
        compose_path = REPO_ROOT / "docker-compose.yml"
        readme_path = REPO_ROOT / "README.md"
        compose_text = compose_path.read_text(encoding="utf-8")
        readme_text = readme_path.read_text(encoding="utf-8")

        for env_var in ("MYSQL_PORT", "BACKEND_PORT"):
            self.assertIn(env_var, compose_text, f"{compose_path} thiếu biến {env_var}")
            self.assertTrue(
                env_var in readme_text,
                f"{readme_path} thiếu hướng dẫn cấu hình {env_var} khi cổng mặc định đang bị chiếm",
            )

    def test_02_readme_documents_adjusting_registration_milestone(self):
        """TC-DR01-03 (tài liệu): Mục Mốc thời gian trong README.md phải nhắc rõ cách dời mốc đăng ký."""
        readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        match = re.search(r"### Mốc thời gian của đợt hiện tại.*", readme_text, flags=re.DOTALL)
        self.assertIsNotNone(match, "README.md thiếu mục '### Mốc thời gian của đợt hiện tại'")
        section = match.group(0)

        has_registration_guidance = (
            "TOPIC_REGISTRATION" in section
            or re.search(r"đăng ký nguyện vọng|dời mốc đăng ký|mở lại.*đăng ký", section, flags=re.IGNORECASE)
            is not None
        )
        self.assertTrue(
            has_registration_guidance,
            "Mục 'Mốc thời gian' trong README.md chỉ nhắc dời mốc đề xuất, chưa hướng dẫn dời/mở lại mốc đăng ký (TOPIC_REGISTRATION).",
        )

    def test_03_seed_registration_window_not_hardcoded_expired(self):
        """TC-DR01-03 (seed SQL): Mốc TOPIC_REGISTRATION trong 03-seed-demo.sql phải động hoặc còn hạn."""
        seed_path = REPO_ROOT / "database" / "db" / "init" / "03-seed-demo.sql"
        seed_text = seed_path.read_text(encoding="utf-8")

        # Nếu dùng ngày tĩnh cứng ('YYYY-MM-DD HH:MM:SS') thì hạn kết thúc phải lớn hơn thời điểm hiện tại.
        static_match = re.search(
            r"\(\s*2\s*,\s*'TOPIC_REGISTRATION'\s*,[^,]+,\s*'(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})'\s*,\s*'(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})'\s*\)",
            seed_text,
        )
        if static_match:
            end_str = static_match.group(2)
            end_dt = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
            self.assertGreater(
                end_dt,
                datetime.now(),
                f"{seed_path}: mốc TOPIC_REGISTRATION bị gán cứng đã hết hạn ({end_str})",
            )
        else:
            # Dùng biểu thức SQL động tính theo thời điểm nạp DB (NOW()/CURDATE()/biến @reg_end)
            self.assertRegex(
                seed_text,
                r"TOPIC_REGISTRATION[\s\S]{0,120}(TIMESTAMP\(|DATE_ADD\(|NOW\(|CURDATE\()",
                f"{seed_path}: không tìm thấy biểu thức ngày động cho mốc TOPIC_REGISTRATION",
            )

    def test_04_live_health_and_demo_student_can_register(self):
        """TC-DR01-02 & TC-DR01-03 (live API): Stack tự dựng healthy và SV quan.lm234906 mở đăng ký được ngay."""
        try:
            health_code, health = http_json("GET", "/health")
        except OSError as err:
            self.fail(f"Không kết nối được backend tại {BASE_URL}: {err}")
        self.assertEqual(health_code, 200, health)
        self.assertEqual(health, {"status": "ok"})

        token = login(DEMO_STUDENT_EMAIL)
        code, state = http_json("GET", "/api/registrations/me", token=token)
        self.assertEqual(code, 200, state)
        reg_window = state["period"]["registration"]
        self.assertIsNotNone(reg_window, "Đợt hiện tại chưa cấu hình mốc TOPIC_REGISTRATION")
        self.assertEqual(
            reg_window["state"],
            "open",
            f"[{BASE_URL}] Mốc đăng ký đang '{reg_window['state']}' ({reg_window['start_at']} -> {reg_window['end_at']}): {state.get('blocked_reason')}",
        )
        self.assertTrue(state["can_edit"], f"[{BASE_URL}] SV mẫu không thể đăng ký: {state.get('blocked_reason')}")
        self.assertIsNone(state["blocked_reason"])

        t_code, catalog = http_json("GET", "/api/topics", token=token)
        self.assertEqual(t_code, 200, catalog)
        open_topics = [t for t in catalog["topics"] if t["status"] == "APPROVED" and not t["is_full"]]
        self.assertGreater(len(open_topics), 0, "Không có đề tài APPROVED còn chỗ để SV demo đăng ký")

    def test_05_live_period_milestones_ordered_and_within_semester(self):
        """TC-DR01-04 (biên thứ tự mốc): 4 mốc của đợt hiện tại không chồng lấn và nằm gọn trong học kỳ."""
        token = login(DEMO_STAFF_EMAIL)
        code, semesters = http_json("GET", "/api/semesters", token=token)
        self.assertEqual(code, 200, semesters)

        current = next((s for s in semesters if s["is_current"]), None)
        self.assertIsNotNone(current, "Không tìm thấy học kỳ hiện tại (is_current=true)")
        sem_start = date.fromisoformat(current["start_date"])
        sem_end = date.fromisoformat(current["end_date"])

        self.assertGreater(len(current["periods"]), 0, "Học kỳ hiện tại chưa có đợt đồ án")
        period = current["periods"][0]
        by_type = {m["type"]: m for m in period["milestones"]}

        order = ("TOPIC_PROPOSAL", "TOPIC_REGISTRATION", "REPORT_SUBMISSION", "DEFENSE")
        for mtype in order:
            self.assertIn(mtype, by_type, f"Đợt hiện tại thiếu mốc {mtype}")
            start_dt = datetime.fromisoformat(by_type[mtype]["start_at"])
            end_dt = datetime.fromisoformat(by_type[mtype]["end_at"])
            self.assertLess(start_dt, end_dt, f"Mốc {mtype} có end_at <= start_at")
            self.assertGreaterEqual(start_dt.date(), sem_start, f"Mốc {mtype} bắt đầu trước học kỳ")
            self.assertLessEqual(end_dt.date(), sem_end, f"Mốc {mtype} kết thúc sau học kỳ")

        for prev_t, next_t in zip(order, order[1:]):
            prev_end = datetime.fromisoformat(by_type[prev_t]["end_at"])
            next_start = datetime.fromisoformat(by_type[next_t]["start_at"])
            self.assertLessEqual(
                prev_end,
                next_start,
                f"Mốc {next_t} ({next_start}) bị chồng lấn với {prev_t} ({prev_end})",
            )

        reg_start = datetime.fromisoformat(by_type["TOPIC_REGISTRATION"]["start_at"])
        reg_end = datetime.fromisoformat(by_type["TOPIC_REGISTRATION"]["end_at"])
        now = datetime.now()
        self.assertTrue(
            reg_start <= now <= reg_end,
            f"Thời điểm hiện tại ({now:%Y-%m-%d %H:%M:%S}) nằm ngoài mốc TOPIC_REGISTRATION ({reg_start} -> {reg_end})",
        )


if __name__ == "__main__":
    unittest.main()
