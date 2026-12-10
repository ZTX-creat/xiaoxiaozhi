"""接口测试：注册、登录、权限、活动增删改查。"""

import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import User
from app.security import hash_password


class ApiTest(unittest.TestCase):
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
            db.add(
                User(
                    username="admin",
                    password_hash=hash_password("admin123456"),
                    display_name="管理员",
                    role="admin",
                )
            )
            db.commit()

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.engine.dispose()

    def _login(self, username: str, password: str) -> dict:
        response = self.client.post("/api/auth/login", json={"username": username, "password": password})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['token']}"}

    def test_register_and_me(self):
        response = self.client.post(
            "/api/auth/register",
            json={"username": "student1", "password": "123456", "display_name": "小明"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        token = response.json()["token"]
        me = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "student")

        duplicate = self.client.post(
            "/api/auth/register", json={"username": "student1", "password": "123456"}
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_login_failure(self):
        response = self.client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        self.assertEqual(response.status_code, 401)

    def test_activities_require_login(self):
        response = self.client.get("/api/activities")
        self.assertEqual(response.status_code, 401)

    def test_admin_crud_and_student_read(self):
        admin_headers = self._login("admin", "admin123456")
        payload = {
            "title": "测试讲座",
            "organizer": "校工会",
            "description": "接口测试",
            "start_at": "2026-12-06T15:00:00",
            "end_at": "2026-12-06T16:00:00",
            "location_id": "library",
            "location_name": "图书馆报告厅",
            "status": "published",
            "is_demo": True,
            "source_url": "",
        }
        created = self.client.post("/api/activities", json=payload, headers=admin_headers)
        self.assertEqual(created.status_code, 201, created.text)
        activity_id = created.json()["id"]

        self.client.post(
            "/api/auth/register",
            json={"username": "student2", "password": "123456", "display_name": "小红"},
        )
        student_headers = self._login("student2", "123456")

        listed = self.client.get("/api/activities", headers=student_headers)
        self.assertEqual(listed.status_code, 200)
        self.assertTrue(any(item["id"] == activity_id for item in listed.json()))

        forbidden = self.client.post("/api/activities", json=payload, headers=student_headers)
        self.assertEqual(forbidden.status_code, 403)

        deleted = self.client.delete(f"/api/activities/{activity_id}", headers=admin_headers)
        self.assertEqual(deleted.status_code, 204)

    def test_campus_route(self):
        headers = self._login("admin", "admin123456")
        response = self.client.get("/api/campus/route", params={"origin": "A3", "destination": "图书馆"}, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.json()["minutes"], 0)


if __name__ == "__main__":
    unittest.main()
