"""软件园校区示意路网。

数据是人工整理的相对位置和步行距离，用于"大概多久能到"的规划参考，
不是测绘坐标，也不是实时导航。距离单位：米。
"""

import heapq
import math
import re

PLACES: dict[str, dict] = {
    "west_gate": {"name": "校园西门", "aliases": ["西门", "西校门"], "zone": "校门"},
    "south_gate": {"name": "南侧校门", "aliases": ["南门", "校门", "主入口"], "zone": "校门"},
    "clock_tower": {"name": "钟楼", "aliases": ["钟楼地标"], "zone": "教学科研区"},
    "a12": {"name": "A1/A2 教学楼", "aliases": ["A1", "A2", "A1楼", "A2楼"], "zone": "教学科研区"},
    "a3": {"name": "A3 教学楼", "aliases": ["A3", "A3楼"], "zone": "教学科研区"},
    "a6810": {"name": "A6/A7/A8/A10 教学楼", "aliases": ["A6", "A7", "A8", "A10", "阶梯教室"], "zone": "教学科研区"},
    "a9": {"name": "A9 教学楼", "aliases": ["A9", "A9楼"], "zone": "教学科研区"},
    "a11": {"name": "A11 教学楼", "aliases": ["A11", "A11楼"], "zone": "教学科研区"},
    "a13": {"name": "A13 教学楼", "aliases": ["A13", "A13楼"], "zone": "教学科研区"},
    "a14": {"name": "A14 教学楼", "aliases": ["A14", "A14楼"], "zone": "教学科研区"},
    "a15": {"name": "A15 教学楼", "aliases": ["A15", "A15楼"], "zone": "教学科研区"},
    "library": {"name": "图书馆（A5）", "aliases": ["图书馆", "A5", "A5楼", "A5图书馆", "报告厅", "自习室", "电子阅览室"], "zone": "文体配套区"},
    "dorm_phase1": {"name": "一期宿舍", "aliases": ["一期宿舍", "4号楼", "5号楼", "11号楼", "13号楼"], "zone": "学生生活区"},
    "dorm_phase2": {"name": "二期宿舍", "aliases": ["二期宿舍", "6号楼", "7号楼", "8号楼", "9号楼"], "zone": "学生生活区"},
    "dorm_phase3": {"name": "三期宿舍", "aliases": ["三期宿舍", "16号楼", "17号楼", "20号楼", "21号楼", "22号楼", "23号楼", "24号楼"], "zone": "学生生活区"},
    "g_dorms": {"name": "G栋宿舍区", "aliases": [*(f"G{i}" for i in range(1, 26)), "G栋", "G区"], "zone": "学生生活区"},
    "b_dorms": {"name": "B栋宿舍区", "aliases": ["B1", "B2", "B3", "B栋", "B区"], "zone": "学生生活区"},
    "c_dorms": {"name": "C栋宿舍区", "aliases": ["C1", "C2", "C3", "C栋", "C区"], "zone": "学生生活区"},
    "canteen1": {"name": "一食堂", "aliases": ["一食堂", "第一食堂"], "zone": "文体配套区"},
    "canteen2": {"name": "二食堂", "aliases": ["二食堂", "第二食堂"], "zone": "文体配套区"},
    "sports": {"name": "运动场（操场）", "aliases": ["操场", "田径场", "运动场", "篮球场", "羽毛球场"], "zone": "文体配套区"},
    "gym": {"name": "体育馆", "aliases": ["体育馆", "球馆"], "zone": "文体配套区"},
    "student_center": {"name": "大学生活动中心", "aliases": ["活动中心", "大学生活动中心"], "zone": "文体配套区"},
    "commercial": {"name": "校内商业街", "aliases": ["商业街", "沿街商铺", "美食街"], "zone": "文体配套区"},
    "east_park": {"name": "实训产业园", "aliases": ["实训产业园", "SOVO", "创业孵化园", "产业园"], "zone": "教学科研区"},
    "hospital": {"name": "校医院", "aliases": ["校医院", "医院", "医务室"], "zone": "文体配套区"},
    "courier": {"name": "快递站", "aliases": ["快递站", "快递驿站", "菜鸟驿站", "快递"], "zone": "文体配套区"},
    "supermarket": {"name": "校内连锁超市", "aliases": ["超市"], "zone": "文体配套区"},
    "bathhouse": {"name": "公共浴池", "aliases": ["浴池", "澡堂"], "zone": "文体配套区"},
    "bus_stop": {"name": "校门口公交站", "aliases": ["公交站", "站点"], "zone": "校外交通"},
    "r_buildings": {"name": "R栋实训楼", "aliases": ["R1", "R2", "R3", "R栋", "实训楼"], "zone": "教学科研区"},
}

# (起点, 终点, 步行距离米, 说明)
EDGES: list[tuple[str, str, int, str]] = [
    ("west_gate", "library", 260, "经教学区向东到图书馆"),
    ("south_gate", "clock_tower", 120, "向北直行至钟楼"),
    ("south_gate", "bus_stop", 80, "出南门即到公交站"),
    ("clock_tower", "a12", 80, "向北到主楼连廊"),
    ("clock_tower", "a3", 180, "沿教学区主路向西北"),
    ("clock_tower", "library", 230, "向西经过教学区"),
    ("clock_tower", "east_park", 260, "向东沿主路前行"),
    ("a12", "a3", 160, "沿教学楼连廊向西北"),
    ("a12", "a6810", 230, "沿教学区主路向北"),
    ("a12", "a11", 80, "沿教学区道路向东"),
    ("a3", "a6810", 170, "沿教学区主路向北"),
    ("a3", "library", 150, "向西走到校园中心"),
    ("a3", "a15", 150, "沿教学区南侧步道向西"),
    # 体育馆在 A15，和操场是两个地方
    ("a15", "gym", 30, "A15 楼内即是体育馆"),
    ("a12", "gym", 50, "沿南侧步道向西"),
    ("a3", "gym", 130, "沿教学区南侧步道向西"),
    ("library", "gym", 170, "向南经教学区到体育馆"),
    ("a6810", "library", 210, "向西南经过教学科研区"),
    ("a6810", "dorm_phase3", 260, "向北下行到山脚生活区"),
    ("a9", "library", 120, "向南到图书馆"),
    ("a9", "a6810", 100, "沿教学区道路向北"),
    ("a11", "sports", 100, "向南到运动场"),
    ("a13", "sports", 140, "向南到运动场"),
    ("a13", "library", 220, "向西南到图书馆"),
    ("a13", "a14", 80, "沿教学区道路向西"),
    ("a14", "sports", 180, "向南到运动场"),
    ("a15", "library", 180, "向东到图书馆"),
    ("a15", "commercial", 130, "向南到生活配套区"),
    ("library", "canteen1", 150, "向西到一食堂"),
    ("library", "sports", 170, "向北到运动场"),
    ("library", "commercial", 210, "向西到沿街商业街"),
    ("library", "hospital", 180, "向西北到后勤服务区"),
    ("dorm_phase1", "canteen1", 70, "一期宿舍旁即为一食堂"),
    ("dorm_phase1", "commercial", 140, "向西到沿街商业街"),
    ("dorm_phase1", "clock_tower", 260, "向南上行到教学核心区"),
    ("dorm_phase2", "bus_stop", 180, "沿临街道路向南到校门口"),
    ("dorm_phase2", "commercial", 190, "沿校外侧道路向西南"),
    ("dorm_phase2", "clock_tower", 360, "沿主路向南上行到钟楼"),
    ("dorm_phase3", "canteen2", 50, "三期宿舍楼下即为二食堂"),
    ("dorm_phase3", "sports", 100, "向东南到运动场"),
    ("dorm_phase3", "courier", 80, "向南到快递站"),
    ("dorm_phase3", "bathhouse", 130, "向东南到公共浴池"),
    ("g_dorms", "sports", 120, "沿生活区道路向南"),
    ("g_dorms", "dorm_phase3", 180, "沿宿舍区主路向东南"),
    ("g_dorms", "commercial", 190, "向南到商业街"),
    ("b_dorms", "sports", 140, "沿生活区道路向西南"),
    ("b_dorms", "g_dorms", 120, "沿宿舍区道路向北"),
    ("c_dorms", "sports", 160, "沿生活区道路向西"),
    ("c_dorms", "b_dorms", 100, "沿宿舍区道路向北"),
    ("canteen1", "supermarket", 70, "向西到生活配套区"),
    ("canteen2", "sports", 90, "向东到运动场"),
    ("canteen2", "courier", 70, "向西到快递站"),
    ("sports", "courier", 90, "向西到快递站"),
    ("sports", "bathhouse", 80, "沿生活区道路向北"),
    ("commercial", "hospital", 180, "沿西侧配套区向北"),
    ("commercial", "supermarket", 60, "沿商业街步行"),
    ("east_park", "dorm_phase3", 320, "向北下行到生活区"),
    ("student_center", "sports", 120, "沿活动中心外道路到运动场"),
    ("student_center", "library", 200, "向东南到图书馆"),
    ("student_center", "commercial", 150, "向西到商业街"),
]

GRAPH: dict[str, list[tuple[str, int, str]]] = {pid: [] for pid in PLACES}
for _a, _b, _meters, _note in EDGES:
    GRAPH[_a].append((_b, _meters, _note))
    GRAPH[_b].append((_a, _meters, f"返回{PLACES[_a]['name']}方向"))

# ---------------------------------------------------------------- 示意图坐标
# 学校示意图（1279 x 1645）上手工标出的路口，用于把文字路线画到图上。
MAP_SIZE = (1279, 1645)
MAP_JUNCTIONS: dict[str, tuple[int, int]] = {
    "west_gate": (481, 1436),
    "steps": (481, 1350),
    "westlane": (395, 1348),
    "a15": (359, 1329),
    "a12": (432, 1349),
    # A3/A5 分开：A5 就是图书馆（图上那栋圆楼），A3 是南侧教学楼
    "a3": (560, 1352),
    "gym": (370, 1335),
    "bend": (670, 1326),
    "plaza": (754, 1263),
    "a9": (676, 1040),
    "cross": (650, 968),
    "circle": (536, 1004),
    "library": (530, 1062),
    "fork": (622, 907),
    "a6810": (589, 816),
    "upper": (550, 711),
    "bridge": (628, 643),
    "northgate": (619, 546),
    "fieldbend": (593, 553),
    "sports": (596, 479),
    "student_center": (470, 445),
    "fieldwest": (339, 569),
    "g_dorms": (345, 451),
    "b_dorms": (711, 1137),
}

MAP_CHAINS = [
    "west_gate steps a12 a3 bend plaza b_dorms a9 cross circle library",
    "steps westlane a15",
    "a3 library",
    "cross fork a6810 upper bridge northgate fieldbend",
    "fieldbend sports",
    "sports student_center",
    "fieldbend fieldwest g_dorms",
]

_MAP_GRAPH: dict[str, list[str]] = {name: [] for name in MAP_JUNCTIONS}
for _chain in MAP_CHAINS:
    _nodes = _chain.split()
    for _left, _right in zip(_nodes, _nodes[1:]):
        _MAP_GRAPH[_left].append(_right)
        _MAP_GRAPH[_right].append(_left)


def _pixel_distance(a: str, b: str) -> float:
    ax, ay = MAP_JUNCTIONS[a]
    bx, by = MAP_JUNCTIONS[b]
    return ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5


def map_points_for_path(place_ids: list[str]) -> list[list[int]]:
    """按实际途经地点连线：没有坐标的地点跳过，重复点合并。"""
    points: list[list[int]] = []
    for place_id in place_ids:
        coord = MAP_JUNCTIONS.get(place_id)
        if coord is None:
            continue
        point = list(coord)
        if points and points[-1] == point:
            continue
        points.append(point)
    return points


def map_points(start: str, end: str) -> list[list[int]]:
    """把起点/终点映射成示意图上的折线（没有坐标就返回空）。"""
    if start not in MAP_JUNCTIONS or end not in MAP_JUNCTIONS:
        return []
    if start == end:
        return [list(MAP_JUNCTIONS[start])]

    queue: list[tuple[float, str]] = [(0.0, start)]
    distances = {start: 0.0}
    previous: dict[str, str] = {}
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances[node]:
            continue
        if node == end:
            break
        for target in _MAP_GRAPH.get(node, []):
            candidate = distance + _pixel_distance(node, target)
            if candidate < distances.get(target, 1e18):
                distances[target] = candidate
                previous[target] = node
                heapq.heappush(queue, (candidate, target))

    if end not in distances:
        return []
    path = [end]
    cursor = end
    while cursor != start:
        cursor = previous[cursor]
        path.append(cursor)
    path.reverse()
    return [list(MAP_JUNCTIONS[name]) for name in path]

_STRIP_PATTERN = re.compile(r"[\s，。？！、,.!?：:；;（）()【】\[\]\"'“”‘’]")
_FILLER_PATTERN = re.compile(
    r"(请问|麻烦|帮我|我想|我要|然后|现在|具体|大概|大约|怎么走|怎么去|怎么到|路线|导航|"
    r"走过去|步行|从|到|去|在|的|了|吗|呢|呀|啊|吧)"
)


def normalize(text: str) -> str:
    return _FILLER_PATTERN.sub("", _STRIP_PATTERN.sub("", str(text or ""))).lower()


def place_public(place_id: str) -> dict:
    data = PLACES[place_id]
    return {"id": place_id, "name": data["name"], "zone": data["zone"], "aliases": data["aliases"]}


def all_places() -> list[dict]:
    return [place_public(pid) for pid in PLACES]


def resolve_place(text: str) -> str | None:
    """把用户说的地点（A3 / 图书馆报告厅 / 二食堂二楼）解析为地点 id。"""
    clean = normalize(text)
    if not clean:
        return None

    exact = [
        pid
        for pid, data in PLACES.items()
        if clean in {normalize(alias) for alias in [data["name"], *data["aliases"]]}
    ]
    if len(exact) == 1:
        return exact[0]

    # 子串匹配：优先最长别名，避免 "A1" 命中 "A15"
    candidates: list[tuple[int, str]] = []
    for pid, data in PLACES.items():
        for alias in [data["name"], *data["aliases"]]:
            key = normalize(alias)
            if key and (key in clean or clean in key):
                candidates.append((len(key), pid))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    best_len = candidates[0][0]
    best = {pid for length, pid in candidates if length == best_len}
    if len(best) == 1:
        return best.pop()
    return None


def search_places(text: str) -> list[str]:
    """找出文本中出现的所有地点 id，按出现顺序去重。"""
    found: list[tuple[int, str]] = []
    for pid, data in PLACES.items():
        best_pos = None
        for alias in [data["name"], *data["aliases"]]:
            pos = str(text).lower().find(alias.lower())
            if pos >= 0 and (best_pos is None or pos < best_pos):
                best_pos = pos
        if best_pos is not None:
            found.append((best_pos, pid))
    found.sort()
    result: list[str] = []
    for _, pid in found:
        if pid not in result:
            result.append(pid)
    return result


def suggestions(text: str, limit: int = 5) -> list[str]:
    """地点没解析出来时，给出几个可能想说的地点名。"""
    clean = normalize(text)
    scored: list[tuple[int, str]] = []
    for pid, data in PLACES.items():
        names = [data["name"], *data["aliases"]]
        score = sum(1 for char in clean if any(char in name for name in names))
        if score:
            scored.append((score, data["name"]))
    scored.sort(reverse=True)
    return [name for _, name in scored[:limit]]


def shortest_distance_m(start: str, end: str) -> int | None:
    if start not in PLACES or end not in PLACES:
        return None
    if start == end:
        return 0
    queue: list[tuple[int, str]] = [(0, start)]
    distances = {start: 0}
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances[node]:
            continue
        if node == end:
            return distance
        for target, meters, _note in GRAPH.get(node, []):
            candidate = distance + meters
            if candidate < distances.get(target, 10**9):
                distances[target] = candidate
                heapq.heappush(queue, (candidate, target))
    return None


def route(start: str, end: str, speed_m_per_min: int = 75) -> dict:
    """返回步行路线：距离、预计分钟数、分段说明。"""
    if start not in PLACES or end not in PLACES:
        raise ValueError("起点或终点不在校园地点库中")
    if start == end:
        return {
            "origin": place_public(start),
            "destination": place_public(end),
            "distance_m": 0,
            "minutes": 0,
            "steps": [],
            "approximate": True,
            "map_points": map_points_for_path([start]),
            "map_size": list(MAP_SIZE),
        }

    queue: list[tuple[int, str]] = [(0, start)]
    distances = {start: 0}
    previous: dict[str, tuple[str, int, str]] = {}
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances[node]:
            continue
        if node == end:
            break
        for target, meters, note in GRAPH.get(node, []):
            candidate = distance + meters
            if candidate < distances.get(target, 10**9):
                distances[target] = candidate
                previous[target] = (node, meters, note)
                heapq.heappush(queue, (candidate, target))

    if end not in distances:
        raise ValueError("当前路网无法连通这两个地点")

    steps: list[dict] = []
    nodes: list[str] = [end]
    cursor = end
    while cursor != start:
        before, meters, note = previous[cursor]
        steps.append(
            {
                "from": PLACES[before]["name"],
                "to": PLACES[cursor]["name"],
                "instruction": note,
                "distance_m": meters,
            }
        )
        nodes.append(before)
        cursor = before
    steps.reverse()
    nodes.reverse()

    distance_m = distances[end]
    minutes = max(1, math.ceil(distance_m / max(speed_m_per_min, 1)))
    # 示意图按照真实途经地点连线，保证和文字路线一致
    points = map_points_for_path(nodes)
    return {
        "origin": place_public(start),
        "destination": place_public(end),
        "distance_m": distance_m,
        "minutes": minutes,
        "steps": steps,
        "approximate": True,
        "map_points": points,
        "map_size": list(MAP_SIZE),
    }
