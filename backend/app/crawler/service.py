"""采集流程：抓列表 → 抓详情 → 结构化 → 存待审草稿；以及审核后的发布。"""

from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import campus
from ..config import Settings
from ..models import Activity, CrawlItem, CrawlRun, CrawlSource
from ..schemas import ActivityIn
from ..timeutil import now
from .extractor import extract_activity
from .fetcher import fetch_html, parse_detail, parse_list


@dataclass
class RunResult:
    source_id: int
    name: str = ""
    fetched: int = 0
    new_items: int = 0
    skipped: int = 0
    failed: int = 0
    not_activity: int = 0
    message: str = ""
    busy: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


def _default_fetch(settings: Settings):
    def _fetch(url: str) -> str:
        return fetch_html(
            url,
            user_agent=settings.crawl_user_agent,
            timeout=settings.crawl_timeout_seconds,
        )

    return _fetch


_FETCH_LOCK = threading.Lock()


def run_source(
    db: Session,
    settings: Settings,
    source: CrawlSource,
    *,
    fetch=None,
    sleep=time.sleep,
) -> RunResult:
    """抓一个数据源。全局只允许一个抓取任务，避免并发写 crawl_items 撞唯一约束。"""
    fetch = fetch or _default_fetch(settings)
    result = RunResult(source_id=source.id, name=source.name)

    if not _FETCH_LOCK.acquire(blocking=False):
        result.busy = True
        result.message = "已有采集任务在运行，请等它结束再试"
        return result

    try:
        try:
            list_page = fetch(source.list_url)
        except Exception as exc:  # noqa: BLE001
            result.message = f"列表页抓取失败：{type(exc).__name__}: {exc}"
            source.last_run_at = now()
            source.last_status = "error"
            source.last_message = result.message[:500]
            db.commit()
            _record_run(db, source, result, "error")
            return result

        limit = min(source.max_items or settings.crawl_max_items, settings.crawl_max_items)
        entries = parse_list(
            list_page,
            source.list_url,
            item_xpath=source.item_xpath,
            link_xpath=source.link_xpath,
            meta_xpath=source.meta_xpath,
            limit=limit,
        )
        keywords = [item.strip() for item in (source.keywords or "").split(",") if item.strip()]
        if keywords:
            entries = [entry for entry in entries if any(key in entry.title for key in keywords)]
        result.fetched = len(entries)

        for entry in entries:
            already = db.scalar(select(CrawlItem).where(CrawlItem.url == entry.url))
            published = db.scalar(select(Activity).where(Activity.source_url == entry.url))
            if already or published:
                result.skipped += 1
                continue

            try:
                detail_page = fetch(entry.url)
                detail = parse_detail(
                    detail_page,
                    title_xpath=source.detail_title_xpath,
                    body_xpath=source.detail_body_xpath,
                )
                published_at = entry.published_at or detail.get("published_at") or date.today()
                extracted = extract_activity(
                    settings,
                    title=detail.get("title") or entry.title,
                    published_at=published_at,
                    body=detail.get("body") or "",
                    author=detail.get("author") or "",
                )
                status = "pending" if extracted.is_activity else "not_activity"
                item = CrawlItem(
                    source_id=source.id,
                    url=entry.url,
                    title=(detail.get("title") or entry.title)[:300],
                    published_at=published_at,
                    raw_text=(detail.get("body") or "")[:8000],
                    extracted=extracted.as_dict(),
                    status=status,
                    error=extracted.note[:500],
                )
                db.add(item)
                db.commit()
                result.new_items += 1
                if status != "pending":
                    result.not_activity += 1
                sleep(settings.crawl_delay_seconds)
            except IntegrityError:
                # 并发的另一个任务刚插入了同一条，按已采处理
                db.rollback()
                result.skipped += 1
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                try:
                    db.add(
                        CrawlItem(
                            source_id=source.id,
                            url=entry.url,
                            title=entry.title[:300],
                            published_at=entry.published_at,
                            status="failed",
                            error=f"{type(exc).__name__}: {exc}"[:500],
                        )
                    )
                    db.commit()
                except Exception:  # noqa: BLE001
                    db.rollback()
                result.failed += 1

        source.last_run_at = now()
        source.last_status = "ok" if result.failed == 0 else "partial"
        result.message = (
            f"列表 {result.fetched} 条：新增 {result.new_items} 条，"
            f"跳过已采 {result.skipped} 条，失败 {result.failed} 条"
        )
        source.last_message = result.message[:500]
        db.commit()
        _record_run(db, source, result, "ok" if result.failed == 0 else "partial")
        return result
    finally:
        _FETCH_LOCK.release()


def _record_run(db: Session, source: CrawlSource, result: RunResult, status: str) -> None:
    try:
        db.add(
            CrawlRun(
                source_id=source.id,
                status=status,
                fetched=result.fetched,
                new_items=result.new_items,
                skipped=result.skipped,
                failed=result.failed,
                not_activity=result.not_activity,
                message=result.message[:500],
            )
        )
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()

def run_all_sources(db: Session, settings: Settings) -> list[RunResult]:
    sources = list(db.scalars(select(CrawlSource).where(CrawlSource.enabled.is_(True))))
    return [run_source(db, settings, source) for source in sources]


def publish_item(db: Session, item: CrawlItem, admin_id: int, payload: ActivityIn) -> Activity:
    if item.status == "approved":
        raise ValueError("这条通知已经发布过了")
    data = payload.model_dump()
    if not data.get("location_id") and data.get("location_name"):
        place = campus.resolve_place(data["location_name"])
        if place:
            data["location_id"] = place
    if data.get("end_at") and data["end_at"] < data["start_at"]:
        raise ValueError("结束时间不能早于开始时间")
    if (data.get("end_at") or data["start_at"]) < now():
        raise ValueError("这场活动已经结束了，不能再发布")

    activity = Activity(**data, created_by=admin_id, source_type="crawl")
    if not activity.source_url:
        activity.source_url = item.url
    db.add(activity)
    db.flush()

    item.status = "approved"
    item.activity_id = activity.id
    item.error = ""
    db.commit()
    db.refresh(activity)
    return activity


def ignore_item(db: Session, item: CrawlItem) -> CrawlItem:
    item.status = "ignored"
    db.commit()
    db.refresh(item)
    return item
