"""首次启动时写入管理员账号和演示活动。"""

from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Activity, CrawlSource, User
from .security import hash_password
from .timeutil import today

DEFAULT_SOURCES = [
    {
        "name": "学校通知公告",
        "list_url": "https://www.neusoft.edu.cn/html/984/",
    },
    {
        "name": "校团委通知公告",
        "list_url": "http://xtw.neusoft.edu.cn/26236/",
        "item_xpath": "//ul[contains(@class,'sidelist24')]/li",
        "link_xpath": ".//a[contains(@class,'normal_title')]",
        "meta_xpath": ".//span[contains(@class,'label_datatime')]",
        "detail_title_xpath": "//div[contains(@class,'layout_txtcontent_title')]",
        "detail_body_xpath": "//div[contains(@class,'layout_txtcontent_content')]",
    },
    {
        "name": "计算机学院新闻通知",
        "list_url": "http://cs.neusoft.edu.cn/24705/",
        "item_xpath": "//ul[contains(@class,'sidelist51')]/li",
        "link_xpath": ".//a[@href]",
        "meta_xpath": ".//span[contains(@class,'label_datatime')]",
        "detail_title_xpath": "//div[contains(@class,'layout_txtcontent_title')]",
        "detail_body_xpath": "//div[contains(@class,'layout_txtcontent_content')]",
    },
]

# 相对"今天"生成的演示数据，保证任何一天运行都能复现"今天有几场工会活动"的场景
DEMO_ACTIVITIES = [
    {
        "day_offset": 0,
        "start": time(14, 0),
        "end": time(15, 30),
        "title": "迎新年教职工读书分享会",
        "organizer": "校工会",
        "location_id": "library",
        "location_name": "图书馆报告厅",
        "description": "校工会组织，教职工分享年度阅读书单，学生可旁听。",
    },
    {
        "day_offset": 0,
        "start": time(16, 0),
        "end": time(17, 0),
        "title": "教职工健康讲座：久坐人群的颈椎养护",
        "organizer": "校工会",
        "location_id": "student_center",
        "location_name": "大学生活动中心",
        "description": "校医院联合校工会举办，含现场问诊。",
    },
    {
        "day_offset": 0,
        "start": time(18, 30),
        "end": time(20, 0),
        "title": "教职工羽毛球友谊赛",
        "organizer": "校工会",
        "location_id": "gym",
        "location_name": "体育馆（A15）",
        "description": "教职工组队参赛，欢迎同学到场加油。",
    },
    {
        "day_offset": 0,
        "start": time(11, 30),
        "end": time(13, 30),
        "title": "冬日志愿服务集市",
        "organizer": "校团委",
        "location_id": "commercial",
        "location_name": "校内商业街",
        "description": "义务维修、旧书漂流、冬季衣物捐赠。",
    },
    {
        "day_offset": 1,
        "start": time(15, 0),
        "end": time(16, 30),
        "title": "AI 前沿讲座：大模型应用落地",
        "organizer": "计算机学院",
        "location_id": "library",
        "location_name": "图书馆报告厅",
        "description": "面向全校开放，介绍大模型在校园服务中的落地案例。",
        "enroll_capacity": 50,
        "enroll_deadline": time(12, 0),
    },
    {
        "day_offset": 1,
        "start": time(19, 0),
        "end": time(20, 30),
        "title": "校园歌手大赛初赛",
        "organizer": "校学生会",
        "location_id": "student_center",
        "location_name": "大学生活动中心",
        "description": "凭学生证入场，可现场报名。",
    },
]


def seed_all(db: Session) -> None:
    settings = get_settings()

    admin = db.scalar(select(User).where(User.username == settings.admin_username))
    if admin is None:
        db.add(
            User(
                username=settings.admin_username,
                password_hash=hash_password(settings.admin_password),
                display_name="系统管理员",
                role="admin",
            )
        )
        db.commit()

    count = db.scalar(select(func.count(Activity.id))) or 0
    if count:
        _seed_source(db)
        return

    base = today()
    for item in DEMO_ACTIVITIES:
        day = base + timedelta(days=item["day_offset"])
        capacity = item.get("enroll_capacity")
        deadline = (
            datetime.combine(day, item["enroll_deadline"]) if item.get("enroll_deadline") else None
        )
        db.add(
            Activity(
                title=item["title"],
                organizer=item["organizer"],
                description=item["description"],
                start_at=datetime.combine(day, item["start"]),
                end_at=datetime.combine(day, item["end"]),
                location_id=item["location_id"],
                location_name=item["location_name"],
                status="published",
                is_demo=True,
                source_url="",
                source_type="seed",
                enroll_enabled=capacity is not None,
                capacity=capacity,
                enroll_deadline=deadline,
            )
        )
    db.commit()
    _seed_source(db)


def _seed_source(db: Session) -> None:
    changed = False
    for item in DEFAULT_SOURCES:
        exists = db.scalar(select(CrawlSource).where(CrawlSource.list_url == item["list_url"]))
        if exists is None:
            payload = {key: value for key, value in item.items() if key not in {"name", "list_url"}}
            db.add(CrawlSource(name=item["name"], list_url=item["list_url"], **payload))
            changed = True
    if changed:
        db.commit()
