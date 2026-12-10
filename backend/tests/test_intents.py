"""“我要去 + 出发提醒”测试：行程计算、取消、到点提醒。"""

import unittest
from datetime import datetime, time, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agent.state import SessionState
from app.agent.tools import ToolContext, execute_tool
from app.config import Settings
from app.database import Base
from app.models import Activity, ActivityIntent, Notification, User
from app.reminders import dispatch_due
from app.timeutil import now, today


class IntentTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.user = User(username="stu", password_hash="x", display_name="学生", role="student")
        self.db.add(self.user)
        self.db.commit()

        tomorrow = today() + timedelta(days=1)
        self.activity = Activity(
            title="接力赛",
            organizer="校工会",
            start_at=datetime.combine(tomorrow, time(12, 0)),
            end_at=datetime.combine(tomorrow, time(13, 0)),
            location_id="sports",
            location_name="三期田径场",
            status="published",
        )
        self.db.add(self.activity)
        self.db.commit()

        self.settings = Settings(llm_api_key="", llm_model="none", walking_speed_m_per_min=75)
        self.ctx = ToolContext(
            db=self.db,
            settings=self.settings,
            state=SessionState(),
            user_text="我要去",
            user_id=self.user.id,
        )

    def tearDown(self):
        self.db.close()

    def test_save_intent_computes_depart_and_reminder(self):
        execution = execute_tool(
            self.ctx,
            "save_intent",
            {"activity_id": self.activity.id, "origin": "A3", "remind_minutes_before": 30},
        )
        self.assertTrue(execution.ok, execution.result)
        result = execution.result
        self.assertEqual(result["walk_minutes"], 5)  # A3 → 运动场 320 米 / 75
        self.assertTrue(result["depart_at"].endswith("11:55"))
        self.assertTrue(result["remind_at"].endswith("11:30"))

        intent = self.db.query(ActivityIntent).one()
        self.assertEqual(intent.status, "going")
        self.assertEqual(intent.user_id, self.user.id)

    def test_default_reminder_uses_walk_time(self):
        execution = execute_tool(
            self.ctx, "save_intent", {"activity_id": self.activity.id, "origin": "A3"}
        )
        self.assertTrue(execution.ok)
        self.assertEqual(execution.result["remind_minutes_before"], 10)  # 步行 5 + 5

    def test_unknown_origin(self):
        execution = execute_tool(
            self.ctx, "save_intent", {"activity_id": self.activity.id, "origin": "火星基地"}
        )
        self.assertFalse(execution.ok)
        self.assertIn("没认出起点", execution.result["error"])

    def test_list_and_cancel(self):
        execute_tool(self.ctx, "save_intent", {"activity_id": self.activity.id, "origin": "A3"})
        listing = execute_tool(self.ctx, "list_my_intents", {})
        self.assertEqual(listing.result["count"], 1)

        cancelled = execute_tool(self.ctx, "cancel_intent", {"activity_id": self.activity.id})
        self.assertTrue(cancelled.ok)
        listing = execute_tool(self.ctx, "list_my_intents", {})
        self.assertEqual(listing.result["count"], 0)

    def test_dispatch_due_creates_notification_once(self):
        execute_tool(self.ctx, "save_intent", {"activity_id": self.activity.id, "origin": "A3"})
        intent = self.db.query(ActivityIntent).one()
        intent.remind_at = now() - timedelta(minutes=1)
        self.db.commit()

        created = dispatch_due(self.db)
        self.assertEqual(len(created), 1)
        notifications = self.db.query(Notification).all()
        self.assertEqual(len(notifications), 1)
        self.assertIn("该出发了", notifications[0].title)
        self.assertIn("步行约 5 分钟", notifications[0].body)

        # 再跑一次不会重复发
        self.assertEqual(dispatch_due(self.db), [])
        self.assertEqual(self.db.query(Notification).count(), 1)

    def test_dispatch_skips_finished_activity(self):
        execute_tool(self.ctx, "save_intent", {"activity_id": self.activity.id, "origin": "A3"})
        self.activity.end_at = now() - timedelta(hours=1)
        intent = self.db.query(ActivityIntent).one()
        intent.remind_at = now() - timedelta(hours=2)
        self.db.commit()

        self.assertEqual(dispatch_due(self.db), [])
        self.assertEqual(self.db.query(Notification).count(), 0)

    def test_save_intent_on_finished_activity(self):
        self.activity.start_at = now() - timedelta(hours=2)
        self.db.commit()
        execution = execute_tool(
            self.ctx, "save_intent", {"activity_id": self.activity.id, "origin": "A3"}
        )
        self.assertFalse(execution.ok)
        self.assertIn("已经开始", execution.result["error"])


if __name__ == "__main__":
    unittest.main()
