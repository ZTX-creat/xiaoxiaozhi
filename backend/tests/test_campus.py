"""校园地点解析与路线计算测试。"""

import unittest

from app import campus


class CampusTest(unittest.TestCase):
    def test_resolve_building_code(self):
        self.assertEqual(campus.resolve_place("A3"), "a3")
        self.assertEqual(campus.resolve_place("A3楼"), "a3")
        self.assertEqual(campus.resolve_place("A5"), "library")  # A5 就是图书馆
        self.assertEqual(campus.resolve_place("A5图书馆"), "library")
        self.assertEqual(campus.resolve_place("G1"), "g_dorms")
        self.assertEqual(campus.resolve_place("A1"), "a12")

    def test_gym_is_at_a15(self):
        # 体育馆在 A15，操场是另一个地方
        self.assertEqual(campus.resolve_place("体育馆"), "gym")
        self.assertEqual(campus.resolve_place("操场"), "sports")
        self.assertEqual(campus.resolve_place("田径场"), "sports")
        data = campus.route("library", "gym", 75)
        self.assertEqual(data["destination"]["name"], "体育馆")
        self.assertEqual(data["distance_m"], 170)
        near = campus.route("a15", "gym", 75)
        self.assertEqual(near["distance_m"], 30)

    def test_a5_is_library(self):
        data = campus.route("a3", "library", 75)
        self.assertEqual(data["destination"]["name"], "图书馆（A5）")
        self.assertEqual(data["distance_m"], 150)
        self.assertEqual(data["minutes"], 2)

    def test_resolve_hall_name(self):
        self.assertEqual(campus.resolve_place("图书馆报告厅"), "library")
        self.assertEqual(campus.resolve_place("大学生活动中心"), "student_center")
        self.assertEqual(campus.resolve_place("从A3出发"), "a3")

    def test_resolve_unknown(self):
        self.assertIsNone(campus.resolve_place("火星基地"))
        self.assertIsNone(campus.resolve_place(""))

    def test_route_minutes(self):
        data = campus.route("a3", "library", 75)
        self.assertEqual(data["distance_m"], 150)
        self.assertEqual(data["minutes"], 2)
        self.assertTrue(data["steps"])
        self.assertEqual(data["origin"]["name"], "A3 教学楼")

    def test_route_same_place(self):
        data = campus.route("library", "library", 75)
        self.assertEqual(data["minutes"], 0)
        self.assertEqual(data["steps"], [])

    def test_search_places(self):
        found = campus.search_places("我从A3去图书馆")
        self.assertIn("a3", found)
        self.assertIn("library", found)

    def test_suggestions(self):
        self.assertTrue(campus.suggestions("图书馆"))

    def test_map_points(self):
        points = campus.map_points("a3", "library")
        self.assertGreaterEqual(len(points), 2)
        self.assertEqual(points[0], list(campus.MAP_JUNCTIONS["a3"]))
        self.assertEqual(points[-1], list(campus.MAP_JUNCTIONS["library"]))

    def test_route_carries_map_points(self):
        data = campus.route("a3", "student_center", 75)
        self.assertGreater(len(data["map_points"]), 2)
        self.assertEqual(data["map_size"], [1279, 1645])

    def test_a3_to_a15_is_direct(self):
        # A3 到 A15 沿南侧步道直接过去，不绕图书馆
        data = campus.route("a3", "a15", 75)
        self.assertEqual(data["distance_m"], 150)
        self.assertEqual(len(data["map_points"]), 2)
        self.assertEqual(data["map_points"][0], list(campus.MAP_JUNCTIONS["a3"]))
        self.assertEqual(data["map_points"][-1], list(campus.MAP_JUNCTIONS["a15"]))

    def test_route_map_follows_actual_path(self):
        # 图书馆（A5）到 A15：没有直连步道，走图书馆西侧
        data = campus.route("library", "a15", 75)
        self.assertEqual(data["distance_m"], 180)
        self.assertEqual(len(data["map_points"]), 2)
        self.assertEqual(data["map_points"][0], list(campus.MAP_JUNCTIONS["library"]))
        self.assertEqual(data["map_points"][-1], list(campus.MAP_JUNCTIONS["a15"]))

    def test_map_points_unknown_place(self):
        self.assertEqual(campus.map_points("a3", "canteen2"), [])


if __name__ == "__main__":
    unittest.main()

