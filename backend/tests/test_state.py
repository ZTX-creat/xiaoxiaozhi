"""会话状态推导测试：待选活动、用户选择、提到过的地点。"""

import unittest

from app.agent.state import analyze, resolve_selection

PENDING = [
    {"index": 1, "id": 1, "title": "读书分享会", "location_id": "library", "location_name": "图书馆报告厅", "start": "14:00", "end": "15:30", "organizer": "校工会"},
    {"index": 2, "id": 2, "title": "健康讲座", "location_id": "student_center", "location_name": "大学生活动中心", "start": "16:00", "end": "17:00", "organizer": "校工会"},
    {"index": 3, "id": 3, "title": "羽毛球赛", "location_id": "sports", "location_name": "体育馆", "start": "18:30", "end": "20:00", "organizer": "校工会"},
]


def tool_row(name: str, result: dict) -> dict:
    return {"role": "tool", "content": "", "payload": {"name": name, "result": result}}


class SelectionTest(unittest.TestCase):
    def test_index_arabic(self):
        self.assertEqual(resolve_selection("第2场", PENDING)["index"], 2)

    def test_index_chinese(self):
        self.assertEqual(resolve_selection("我选第二场", PENDING)["index"], 2)

    def test_bare_number(self):
        self.assertEqual(resolve_selection("3", PENDING)["index"], 3)

    def test_title_match(self):
        self.assertEqual(resolve_selection("健康讲座吧", PENDING)["index"], 2)

    def test_out_of_range(self):
        self.assertIsNone(resolve_selection("第9场", PENDING))

    def test_unrelated(self):
        self.assertIsNone(resolve_selection("今天有什么活动", PENDING))


class AnalyzeTest(unittest.TestCase):
    def test_pending_from_tool_result(self):
        history = [
            {"role": "user", "content": "今天工会有啥活动", "payload": {}},
            tool_row("list_activities", {"count": 3, "activities": [
                {"id": 1, "title": "读书分享会", "location_id": "library", "location_name": "图书馆报告厅", "start": "14:00", "end": "15:30"},
                {"id": 2, "title": "健康讲座", "location_id": "student_center", "location_name": "大学生活动中心", "start": "16:00", "end": "17:00"},
                {"id": 3, "title": "羽毛球赛", "location_id": "sports", "location_name": "体育馆", "start": "18:30", "end": "20:00"},
            ]}),
        ]
        state = analyze(history, "第二场")
        self.assertEqual(len(state.pending), 3)
        self.assertEqual(state.selection["index"], 2)
        self.assertTrue(state.awaiting_choice is False)

    def test_route_clears_pending(self):
        history = [
            tool_row("list_activities", {"count": 2, "activities": [
                {"id": 1, "title": "A", "location_id": "library", "location_name": "图书馆"},
                {"id": 2, "title": "B", "location_id": "sports", "location_name": "体育馆"},
            ]}),
            tool_row("walk_route", {"minutes": 5}),
        ]
        state = analyze(history, "到了吗")
        self.assertEqual(state.pending, [])

    def test_places_mentioned(self):
        history = [{"role": "user", "content": "我从A3过去", "payload": {}}]
        state = analyze(history, "多久能到图书馆")
        self.assertIn("a3", state.mentioned_places)
        self.assertIn("library", state.mentioned_places)


if __name__ == "__main__":
    unittest.main()

