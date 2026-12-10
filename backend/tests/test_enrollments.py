"""系统内报名测试：名额、候补、取消与转正。"""

import unittest
from datetime import datetime, time, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agent.state import SessionState
from app.agent.tools import ToolContext, execute_tool
from app.config import Settings
from app.database import Base
from app.models import Activity, Enrollment, Notification, User
from app.timeutil import now, today


class EnrollmentTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()

        self.users = []
        for index in range(2):
            user = User(username=f"u{index}", password_hash="x", display_name=f"用户{index}", role="student")
            self.db.add(user)
            self.users.append(user)
        self.db.commit()

        self.activity = Activity(
            title="AI 讲座",
            organizer="计算机学院",
            start_at=datetime.combine(today() + timedelta(days=1), time(15, 0)),
            end_at=datetime.combine(today() + timedelta(days=1), time(16, 30)),
            location_id="library",
            location_name="图书馆报告厅",
            status="published",
            enroll_enabled=True,
            capacity=1,
            enroll_deadline=datetime.combine(today() + timedelta(days=1), time(12, 0)),
        )
        self.db.add(self.activity)
        self.db.commit()

        self.settings = Settings(llm_api_key="", llm_model="none")

    def tearDown(self):
        self.db.close()

    def ctx(self, user_index: int) -> ToolContext:
        return ToolContext(
            db=self.db,
            settings=self.settings,
            state=SessionState(),
            user_id=self.users[user_index].id,
        )

    def test_capacity_and_waitlist(self):
        first = execute_tool(self.ctx(0), "enroll_activity", {"activity_id": self.activity.id})
        self.assertTrue(first.ok, first.result)
        self.assertEqual(first.result["status"], "confirmed")
        self.assertEqual(first.result["remaining"], 0)

        second = execute_tool(self.ctx(1), "enroll_activity", {"activity_id": self.activity.id})
        self.assertTrue(second.ok)
        self.assertEqual(second.result["status"], "waitlist")
        self.assertEqual(second.result["position"], 1)

        # 重复报名不会新增记录
        again = execute_tool(self.ctx(1), "enroll_activity", {"activity_id": self.activity.id})
        self.assertTrue(again.result["already"])
        self.assertEqual(self.db.query(Enrollment).count(), 2)

    def test_cancel_promotes_waitlist(self):
        execute_tool(self.ctx(0), "enroll_activity", {"activity_id": self.activity.id})
        execute_tool(self.ctx(1), "enroll_activity", {"activity_id": self.activity.id})

        result = execute_tool(self.ctx(0), "cancel_enrollment", {"activity_id": self.activity.id})
        self.assertTrue(result.ok)
        self.assertTrue(result.result["promoted"])

        promoted = (
            self.db.query(Enrollment)
            .filter(Enrollment.user_id == self.users[1].id)
            .one()
        )
        self.assertEqual(promoted.status, "confirmed")
        notification = self.db.query(Notification).one()
        self.assertIn("候补转正", notification.title)

    def test_deadline_passed(self):
        self.activity.enroll_deadline = now() - timedelta(minutes=5)
        self.db.commit()
        result = execute_tool(self.ctx(0), "enroll_activity", {"activity_id": self.activity.id})
        self.assertFalse(result.ok)
        self.assertIn("截止", result.result["error"])

    def test_not_open(self):
        self.activity.enroll_enabled = False
        self.db.commit()
        result = execute_tool(self.ctx(0), "enroll_activity", {"activity_id": self.activity.id})
        self.assertFalse(result.ok)
        self.assertIn("没有开放", result.result["error"])

    def test_list_my_enrollments(self):
        execute_tool(self.ctx(0), "enroll_activity", {"activity_id": self.activity.id})
        listing = execute_tool(self.ctx(0), "list_my_enrollments", {})
        self.assertEqual(listing.result["count"], 1)
        self.assertEqual(listing.result["items"][0]["status"], "confirmed")

    def test_unlimited_capacity(self):
        self.activity.capacity = None
        self.db.commit()
        for index in range(2):
            result = execute_tool(self.ctx(index), "enroll_activity", {"activity_id": self.activity.id})
            self.assertEqual(result.result["status"], "confirmed")
        self.assertIsNone(result.result["remaining"])


if __name__ == "__main__":
    unittest.main()
