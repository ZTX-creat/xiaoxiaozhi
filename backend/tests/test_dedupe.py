"""过期归档与多渠道去重测试。"""

import unittest
from datetime import datetime, time, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.crawler.service import publish_item
from app.database import Base
from app.dedupe import find_similar, normalize_title, title_similarity
from app.lifecycle import expire_overdue
from app.models import Activity, CrawlItem, CrawlSource
from app.schemas import ActivityIn
from app.timeutil import now, today


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()

    def tearDown(self):
        self.db.close()

    def _activity(self, **kwargs) -> Activity:
        payload = dict(
            title="测试活动",
            start_at=now() + timedelta(days=1),
            end_at=now() + timedelta(days=1, hours=2),
            status="published",
        )
        payload.update(kwargs)
        activity = Activity(**payload)
        self.db.add(activity)
        self.db.commit()
        return activity

    def test_expire_overdue(self):
        self._activity(title="已结束", start_at=now() - timedelta(days=2), end_at=now() - timedelta(days=2))
        future = self._activity(title="未开始", start_at=now() + timedelta(days=1))
        changed = expire_overdue(self.db)
        self.assertEqual(changed, 1)
        rows = {row.title: row.status for row in self.db.query(Activity).all()}
        self.assertEqual(rows["已结束"], "expired")
        self.assertEqual(rows["未开始"], future.status)

    def test_expire_without_end_at(self):
        self._activity(title="无结束时间", start_at=now() - timedelta(hours=3), end_at=None)
        self.assertEqual(expire_overdue(self.db), 1)

    def test_demo_activity_not_expired(self):
        self._activity(
            title="演示活动",
            start_at=now() - timedelta(days=3),
            end_at=now() - timedelta(days=3),
            is_demo=True,
        )
        self.assertEqual(expire_overdue(self.db), 0)
        self.assertEqual(self.db.query(Activity).one().status, "published")


class DedupeTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.start = datetime.combine(today() + timedelta(days=1), time(15, 0))
        self.activity = Activity(
            title="关于举办AI前沿讲座的通知",
            start_at=self.start,
            end_at=self.start + timedelta(hours=1),
            location_id="library",
            location_name="图书馆",
            status="published",
        )
        self.db.add(self.activity)
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_normalize(self):
        self.assertEqual(normalize_title("关于举办AI前沿讲座的通知"), "AI前沿讲座")
        self.assertEqual(normalize_title("AI前沿讲座"), "AI前沿讲座")
        self.assertGreater(title_similarity("关于举办AI前沿讲座的通知", "AI前沿讲座"), 0.9)

    def test_find_similar_same_event(self):
        found = find_similar(
            self.db,
            title="AI 前沿讲座（计算机学院）",
            start_at=self.start + timedelta(minutes=30),
            location_id="library",
        )
        self.assertTrue(found)
        self.assertEqual(found[0][0].id, self.activity.id)
        self.assertGreaterEqual(found[0][1], 0.7)

    def test_find_similar_different_time(self):
        found = find_similar(
            self.db,
            title="AI 前沿讲座",
            start_at=self.start + timedelta(days=2),
            location_id="library",
        )
        self.assertFalse(found)

    def test_publish_duplicate_is_rejected_by_caller(self):
        source = CrawlSource(name="测试源", list_url="https://example.com/list")
        self.db.add(source)
        self.db.commit()
        item = CrawlItem(
            source_id=source.id,
            url="https://example.com/a.html",
            title="AI讲座",
            status="pending",
        )
        self.db.add(item)
        self.db.commit()

        payload = ActivityIn(
            title="AI 前沿讲座",
            start_at=self.start,
            end_at=self.start + timedelta(hours=1),
            location_id="library",
            status="published",
        )
        found = find_similar(
            self.db, title=payload.title, start_at=payload.start_at, location_id=payload.location_id
        )
        self.assertTrue(found)

    def test_publish_rejects_finished_activity(self):
        source = CrawlSource(name="源2", list_url="https://example.com/2")
        self.db.add(source)
        self.db.commit()
        item = CrawlItem(source_id=source.id, url="https://example.com/b.html", status="pending")
        self.db.add(item)
        self.db.commit()
        payload = ActivityIn(
            title="过期活动",
            start_at=now() - timedelta(days=1),
            status="published",
        )
        with self.assertRaises(ValueError):
            publish_item(self.db, item, admin_id=1, payload=payload)


if __name__ == "__main__":
    unittest.main()
