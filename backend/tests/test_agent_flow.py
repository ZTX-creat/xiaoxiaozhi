"""ReAct 主循环测试：用脚本化的假模型验证两轮工具调用。"""

import json
import unittest
from datetime import datetime, time
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agent.runner import run_turn
from app.config import Settings
from app.database import Base
from app.models import Activity
from app.timeutil import today

SCRIPT: list[dict] = []


class FakeClient:
    def __init__(self, settings):
        self.settings = settings

    def chat(self, messages, tools=None, temperature=0.3):
        if not SCRIPT:
            return {"role": "assistant", "content": "（脚本用完了）", "tool_calls": []}
        return SCRIPT.pop(0)


def tool_call(call_id: str, name: str, arguments: dict) -> dict:
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)},
            }
        ],
    }


def final(text: str) -> dict:
    return {"role": "assistant", "content": text, "tool_calls": []}


class ReactFlowTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        base = today()
        self.db.add_all(
            [
                Activity(
                    title="读书分享会",
                    organizer="校工会",
                    start_at=datetime.combine(base, time(14, 0)),
                    end_at=datetime.combine(base, time(15, 30)),
                    location_id="library",
                    location_name="图书馆报告厅",
                    status="published",
                ),
                Activity(
                    title="健康讲座",
                    organizer="校工会",
                    start_at=datetime.combine(base, time(16, 0)),
                    end_at=datetime.combine(base, time(17, 0)),
                    location_id="student_center",
                    location_name="大学生活动中心",
                    status="published",
                ),
            ]
        )
        self.db.commit()
        self.settings = Settings(llm_api_key="test-key", llm_model="fake-model")

    def tearDown(self):
        self.db.close()

    def test_full_two_turn_flow(self):
        SCRIPT.clear()
        SCRIPT.extend(
            [
                tool_call("call_1", "list_activities", {"date": today().isoformat(), "organizer": "工会"}),
                final("今天工会有 2 场活动，你想去哪一场？"),
            ]
        )
        with patch("app.agent.runner.DeepSeekClient", FakeClient):
            first = run_turn(
                self.db,
                self.settings,
                [],
                "今天学校工会有啥活动吗？有的话我从A3多久能到活动现场？",
            )

        self.assertEqual(len(first.steps), 1)
        self.assertEqual(first.steps[0]["name"], "list_activities")
        self.assertTrue(first.steps[0]["ok"])
        self.assertEqual(len(first.choices), 2)
        self.assertIn("哪一场", first.answer)

        history = [{"role": "user", "content": "今天学校工会有啥活动吗？", "payload": {}}]
        history.extend(first.trace)
        history.append(
            {
                "role": "assistant",
                "content": first.answer,
                "payload": {"steps": first.steps, "choices": first.choices},
            }
        )

        SCRIPT.clear()
        SCRIPT.extend(
            [
                tool_call("call_2", "walk_route", {"origin": "A3", "destination": "大学生活动中心"}),
                final("从 A3 走到大学生活动中心大约 5 分钟，350 米左右。"),
            ]
        )
        with patch("app.agent.runner.DeepSeekClient", FakeClient):
            second = run_turn(self.db, self.settings, history, "第二场")

        self.assertEqual(len(second.steps), 1)
        self.assertEqual(second.steps[0]["name"], "walk_route")
        self.assertTrue(second.steps[0]["ok"])
        self.assertEqual(second.steps[0]["result"]["minutes"], 5)
        self.assertEqual(second.choices, [])
        self.assertIn("分钟", second.answer)

    def test_route_blocked_before_choice(self):
        """没选活动就想直接算某场活动场地，工具应拒绝。"""
        from app.agent.state import SessionState
        from app.agent.tools import ToolContext, execute_tool

        state = SessionState(
            pending=[
                {"index": 1, "id": 1, "title": "A", "location_id": "library"},
                {"index": 2, "id": 2, "title": "B", "location_id": "student_center"},
            ]
        )
        ctx = ToolContext(db=self.db, settings=self.settings, state=state, user_text="多久能到")
        execution = execute_tool(ctx, "walk_route", {"origin": "A3", "destination": "大学生活动中心"})
        self.assertFalse(execution.ok)
        self.assertIn("还没决定", execution.result["error"])

    def test_minutes_guard_triggers_retry(self):
        """模型没调工具就报分钟数，应被校验拦截一次并重试。"""
        SCRIPT.clear()
        SCRIPT.extend(
            [
                final("走过去大概 5 分钟。"),
                tool_call("call_3", "walk_route", {"origin": "A3", "destination": "图书馆"}),
                final("从 A3 到图书馆步行约 2 分钟，150 米。"),
            ]
        )
        with patch("app.agent.runner.DeepSeekClient", FakeClient):
            result = run_turn(self.db, self.settings, [], "从A3到图书馆要多久？")
        self.assertEqual(len(result.steps), 1)
        self.assertEqual(result.steps[0]["name"], "walk_route")
        self.assertIn("2 分钟", result.answer)


if __name__ == "__main__":
    unittest.main()

