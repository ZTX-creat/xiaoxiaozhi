"""通知采集测试：用离线 HTML 夹具验证解析与抽取，不访问外网。"""

import unittest
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.crawler.extractor import extract_activity
from app.crawler.fetcher import parse_detail, parse_list
from app.crawler.service import ignore_item, publish_item, run_source
from app.crawler import service as crawl_service
from app.database import Base
from app.models import Activity, CrawlItem, CrawlSource
from app.schemas import ActivityIn

FIXTURES = Path(__file__).parent / "fixtures"


class ParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.list_html = (FIXTURES / "list-984.html").read_text(encoding="utf-8")
        cls.detail_html = (FIXTURES / "detail-8338.html").read_text(encoding="utf-8")

    def test_parse_list(self):
        entries = parse_list(self.list_html, "https://www.neusoft.edu.cn/html/984/", limit=5)
        self.assertEqual(len(entries), 5)
        first = entries[0]
        self.assertIn("接力赛", first.title)
        self.assertEqual(first.published_at, date(2026, 12, 3))
        self.assertTrue(first.url.startswith("https://www.neusoft.edu.cn/html/984/2026-12-03/"))

    def test_parse_list_skips_external_site(self):
        entries = parse_list(self.list_html, "https://www.neusoft.edu.cn/html/984/", limit=20)
        self.assertTrue(all("xinhuanet.com" not in item.url for item in entries))
        self.assertTrue(all("neusoft.edu.cn" in item.url for item in entries))

    def test_parse_detail(self):
        detail = parse_detail(self.detail_html)
        self.assertIn("接力赛", detail["title"])
        self.assertEqual(detail["author"], "校工会")
        self.assertIn("12月9日12:00", detail["body"])
        self.assertGreater(len(detail["body"]), 200)


class ExtractTest(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(llm_api_key="", llm_model="none")
        self.detail = parse_detail((FIXTURES / "detail-8338.html").read_text(encoding="utf-8"))

    def test_heuristic_extracts_time_and_place(self):
        result = extract_activity(
            self.settings,
            title=self.detail["title"],
            published_at=self.detail["published_at"],
            body=self.detail["body"],
            author=self.detail["author"],
        )
        self.assertTrue(result.is_activity)
        self.assertEqual(result.start_at, "2026-12-09T12:00")
        self.assertEqual(result.location_name, "软件园校区三期田径场")
        self.assertEqual(result.organizer, "校工会")
        self.assertEqual(result.method, "heuristic")

    def test_non_activity_text(self):
        result = extract_activity(
            self.settings,
            title="关于实验室智能体上线试运行的通知",
            published_at=date(2026, 10, 27),
            body="实验室智能体平台将于本周上线试运行，请各位老师按说明使用。",
            author="教务处",
        )
        self.assertFalse(result.is_activity)


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        source = CrawlSource(name="测试源", list_url="https://example.edu.cn/list/")
        self.db.add(source)
        self.db.commit()
        self.source = source
        self.item = CrawlItem(
            source_id=source.id,
            url="https://example.edu.cn/content-1.html",
            title="测试活动",
            published_at=date(2026, 12, 3),
            extracted={"is_activity": True, "start_at": "2026-12-09T12:00"},
            status="pending",
        )
        self.db.add(self.item)
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def _payload(self) -> ActivityIn:
        return ActivityIn(
            title="第八届接力赛",
            organizer="校工会",
            description="测试",
            start_at=datetime(2026, 12, 9, 12, 0),
            end_at=None,
            location_id="",
            location_name="软件园校区三期田径场",
            status="published",
            is_demo=False,
            source_url="",
        )

    def test_publish_creates_activity(self):
        activity = publish_item(self.db, self.item, admin_id=1, payload=self._payload())
        self.assertEqual(activity.source_type, "crawl")
        self.assertEqual(activity.location_id, "sports")  # “田径场” 映射到运动场
        self.assertEqual(self.item.status, "approved")
        self.assertEqual(self.item.activity_id, activity.id)
        self.assertEqual(activity.source_url, self.item.url)

    def test_publish_twice_fails(self):
        publish_item(self.db, self.item, admin_id=1, payload=self._payload())
        with self.assertRaises(ValueError):
            publish_item(self.db, self.item, admin_id=1, payload=self._payload())

    def test_ignore(self):
        ignore_item(self.db, self.item)
        self.assertEqual(self.item.status, "ignored")


class CrawlConcurrencyTest(unittest.TestCase):
    """并发抓取：同一时间只允许一个任务；重复 URL 不应把整次抓取搞崩。"""

    def setUp(self):
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine, expire_on_commit=False)
        self.db = self.Session()
        self.settings = Settings(llm_api_key="", llm_model="none")
        self.source = CrawlSource(
            name="测试源", list_url="https://www.neusoft.edu.cn/html/984/"
        )
        self.db.add(self.source)
        self.db.commit()
        self.list_html = (FIXTURES / "list-984.html").read_text(encoding="utf-8")
        self.detail_html = (FIXTURES / "detail-8338.html").read_text(encoding="utf-8")

    def tearDown(self):
        self.db.close()

    def test_busy_lock(self):
        acquired = crawl_service._FETCH_LOCK.acquire(blocking=False)
        try:
            result = run_source(
                self.db, self.settings, self.source, fetch=lambda url: "", sleep=lambda _: None
            )
        finally:
            if acquired:
                crawl_service._FETCH_LOCK.release()
        self.assertTrue(result.busy)

    def test_duplicate_url_does_not_crash_run(self):
        def fetch(url: str) -> str:
            if url == self.source.list_url:
                return self.list_html
            # 模拟并发任务抢先插入了同一条
            self.db.add(CrawlItem(source_id=self.source.id, url=url, status="pending"))
            self.db.commit()
            return self.detail_html

        result = run_source(self.db, self.settings, self.source, fetch=fetch, sleep=lambda _: None)
        self.assertFalse(result.busy)
        self.assertGreater(result.fetched, 0)
        self.assertEqual(result.new_items, 0)
        self.assertEqual(result.skipped, result.fetched)
        self.assertEqual(result.failed, 0)


if __name__ == "__main__":
    unittest.main()
