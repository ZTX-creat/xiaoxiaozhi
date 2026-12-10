"""管理端接口测试：权限、用户、设置、报名名单、概览。"""

import unittest
from datetime import datetime, timedelta, time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Activity, User
from app.security import hash_password
from app.timeutil import today


class AdminApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, expire_on_commit=False)

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        cls.client = TestClient(app)

        with cls.Session() as db:
            for username, role in (("root", "admin"), ("ops", "operator"), ("stu", "student")):
                db.add(
                    User(
                        username=username,
                        password_hash=hash_password("123456"),
                        display_name=username,
                        role=role,
                    )
                )
            db.commit()

        tomorrow = today() + timedelta(days=1)
        with cls.Session() as db:
            activity = Activity(
                title="报名测试活动",
                start_at=datetime.combine(tomorrow, time(15, 0)),
                end_at=datetime.combine(tomorrow, time(16, 0)),
                status="published",
                enroll_enabled=True,
                capacity=1,
            )
            db.add(activity)
            db.add(
                User(username="stu2", password_hash=hash_password("123456"), display_name="学生二", role="student")
            )
            db.commit()
            cls.activity_id = activity.id

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.engine.dispose()

    def _login(self, username: str) -> dict:
        response = self.client.post("/api/auth/login", json={"username": username, "password": "123456"})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['token']}"}

    def test_permissions(self):
        student = self._login("stu")
        self.assertEqual(self.client.get("/api/admin/overview", headers=student).status_code, 403)

        operator = self._login("ops")
        self.assertEqual(self.client.get("/api/admin/overview", headers=operator).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/users", headers=operator).status_code, 403)

        root = self._login("root")
        self.assertEqual(self.client.get("/api/admin/users", headers=root).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/settings", headers=root).status_code, 200)

    def test_disable_user_blocks_login(self):
        root = self._login("root")
        users = self.client.get("/api/admin/users", headers=root, params={"q": "stu2"}).json()
        student = users[0]
        response = self.client.patch(
            f"/api/admin/users/{student['id']}", json={"disabled": True}, headers=root
        )
        self.assertEqual(response.status_code, 200)
        blocked = self.client.post("/api/auth/login", json={"username": "stu2", "password": "123456"})
        self.assertEqual(blocked.status_code, 403)

    def test_settings_roundtrip(self):
        root = self._login("root")
        updated = self.client.put(
            "/api/admin/settings", json={"walking_speed_m_per_min": "80"}, headers=root
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["walking_speed_m_per_min"], "80")
        self.client.put("/api/admin/settings", json={"walking_speed_m_per_min": "75"}, headers=root)

    def test_roster_manual_add_and_promote(self):
        root = self._login("root")
        added = self.client.post(
            f"/api/admin/activities/{self.activity_id}/enrollments",
            json={"username": "stu"},
            headers=root,
        )
        self.assertEqual(added.status_code, 201, added.text)
        self.assertEqual(added.json()["confirmed"], 1)

        second = self.client.post(
            f"/api/admin/activities/{self.activity_id}/enrollments",
            json={"username": "stu2"},
            headers=root,
        )
        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.json()["waitlist"], 1)

        first_id = second.json()["items"][0]["id"]
        removed = self.client.delete(
            f"/api/admin/activities/{self.activity_id}/enrollments/{first_id}", headers=root
        )
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(removed.json()["confirmed"], 1)
        self.assertEqual(removed.json()["waitlist"], 0)

    def test_audit_log_written(self):
        root = self._login("root")
        users = self.client.get("/api/admin/users", headers=root, params={"q": "ops"}).json()
        self.client.patch(
            f"/api/admin/users/{users[0]['id']}", json={"display_name": "运营A"}, headers=root
        )
        logs = self.client.get("/api/admin/audit-logs", headers=root, params={"limit": 50}).json()
        self.assertTrue(any(item["action"] == "user.update" for item in logs))

    def test_overview_counts(self):
        root = self._login("root")
        data = self.client.get("/api/admin/overview", headers=root).json()
        self.assertIn("pending_drafts", data)
        self.assertIn("students", data)


if __name__ == "__main__":
    unittest.main()
