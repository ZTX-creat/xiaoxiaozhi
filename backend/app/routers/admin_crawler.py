"""管理员：通知采集源、待审核草稿、发布为活动。"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..config import get_settings
from ..crawler.service import ignore_item, publish_item, run_source
from ..database import get_db
from ..dedupe import find_similar
from ..deps import require_admin
from ..models import Activity, CrawlItem, CrawlRun, CrawlSource, User
from ..schemas import (
    ActivityIn,
    ActivityOut,
    CrawlItemOut,
    CrawlRunLogOut,
    CrawlRunOut,
    CrawlSourceIn,
    CrawlSourceOut,
    CrawlSourceUpdate,
)

router = APIRouter(prefix="/api/admin", tags=["crawler"])


def _source_out(source: CrawlSource, pending: int = 0) -> CrawlSourceOut:
    return CrawlSourceOut(
        id=source.id,
        name=source.name,
        list_url=source.list_url,
        enabled=source.enabled,
        max_items=source.max_items,
        keywords=source.keywords,
        last_run_at=source.last_run_at,
        last_status=source.last_status,
        last_message=source.last_message,
        pending_count=pending,
    )


@router.get("/sources", response_model=list[CrawlSourceOut])
def list_sources(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[CrawlSourceOut]:
    sources = list(db.scalars(select(CrawlSource).order_by(CrawlSource.id)))
    rows = db.execute(
        select(CrawlItem.source_id, func.count(CrawlItem.id))
        .where(CrawlItem.status == "pending")
        .group_by(CrawlItem.source_id)
    ).all()
    counts = {source_id: count for source_id, count in rows}
    return [_source_out(source, counts.get(source.id, 0)) for source in sources]


@router.post("/sources", response_model=CrawlSourceOut, status_code=201)
def create_source(
    payload: CrawlSourceIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CrawlSourceOut:
    if not payload.list_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="列表页地址必须是 http/https 链接")
    exists = db.scalar(select(CrawlSource).where(CrawlSource.list_url == payload.list_url))
    if exists:
        raise HTTPException(status_code=400, detail="这个列表页已经添加过了")
    source = CrawlSource(**payload.model_dump())
    db.add(source)
    db.commit()
    db.refresh(source)
    return _source_out(source)


@router.post("/sources/{source_id}/fetch", response_model=CrawlRunOut)
def fetch_source(
    source_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
 ) -> CrawlRunOut:
    source = db.get(CrawlSource, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="数据源不存在")
    try:
        result = run_source(db, get_settings(), source)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"抓取失败：{type(exc).__name__}: {exc}") from exc
    if result.busy:
        raise HTTPException(status_code=409, detail=result.message)
    log_action(
        db, admin, "crawl.fetch", target_type="source", target_id=source.id,
        detail=result.message[:400],
    )
    db.commit()
    return CrawlRunOut(**result.as_dict())


@router.patch("/sources/{source_id}", response_model=CrawlSourceOut)
def update_source(
    source_id: int,
    payload: CrawlSourceUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CrawlSourceOut:
    source = db.get(CrawlSource, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="数据源不存在")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(source, key, value)
    log_action(db, admin, "source.update", target_type="source", target_id=source.id, detail=str(changes)[:400])
    db.commit()
    db.refresh(source)
    pending = db.scalar(
        select(func.count(CrawlItem.id)).where(
            CrawlItem.source_id == source.id, CrawlItem.status == "pending"
        )
    )
    return _source_out(source, int(pending or 0))


@router.delete("/sources/{source_id}", status_code=204)
def delete_source(
    source_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    source = db.get(CrawlSource, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="数据源不存在")
    db.query(CrawlItem).filter(
        CrawlItem.source_id == source_id, CrawlItem.status != "approved"
    ).delete(synchronize_session=False)
    db.query(CrawlRun).filter(CrawlRun.source_id == source_id).delete(synchronize_session=False)
    log_action(db, admin, "source.delete", target_type="source", target_id=source_id, detail=source.name)
    db.delete(source)
    db.commit()


@router.get("/sources/{source_id}/runs", response_model=list[CrawlRunLogOut])
def source_runs(
    source_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[CrawlRunLogOut]:
    rows = db.scalars(
        select(CrawlRun)
        .where(CrawlRun.source_id == source_id)
        .order_by(CrawlRun.id.desc())
        .limit(limit)
    )
    return [CrawlRunLogOut.model_validate(row) for row in rows]


@router.get("/crawl-items", response_model=list[CrawlItemOut])
def list_crawl_items(
    status: str = Query(default="pending"),
    source_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[CrawlItemOut]:
    stmt = select(CrawlItem)
    if status and status != "all":
        stmt = stmt.where(CrawlItem.status == status)
    if source_id:
        stmt = stmt.where(CrawlItem.source_id == source_id)
    stmt = stmt.order_by(CrawlItem.published_at.desc().nullslast(), CrawlItem.id.desc()).limit(limit)
    return [CrawlItemOut.model_validate(row) for row in db.scalars(stmt)]


@router.post("/crawl-items/{item_id}/publish", response_model=ActivityOut, status_code=201)
def publish_crawl_item(
    item_id: int,
    payload: ActivityIn,
    force: bool = Query(default=False, description="已知重复但仍要新建"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ActivityOut:
    item = db.get(CrawlItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="草稿不存在")

    if not force:
        similar = find_similar(
            db, title=payload.title, start_at=payload.start_at, location_id=payload.location_id
        )
        if similar:
            activity, value = similar[0]
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"疑似与已有活动重复：{activity.title}",
                    "candidate": {
                        "id": activity.id,
                        "title": activity.title,
                        "start_at": activity.start_at.isoformat(timespec="minutes"),
                        "score": value,
                    },
                },
            )

    try:
        activity = publish_item(db, item, admin.id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    log_action(
        db, admin, "crawl.publish" if not force else "crawl.publish_forced",
        target_type="activity", target_id=activity.id, detail=activity.title[:200],
    )
    db.commit()
    return ActivityOut.model_validate(activity)


@router.post("/crawl-items/{item_id}/merge", response_model=ActivityOut)
def merge_crawl_item(
    item_id: int,
    activity_id: int = Query(..., description="合并到的已有活动 id"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ActivityOut:
    item = db.get(CrawlItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    activity = db.get(Activity, activity_id)
    if activity is None:
        raise HTTPException(status_code=404, detail="要合并到的活动不存在")

    sources = list(activity.extra_sources or [])
    if item.url not in sources and item.url != activity.source_url:
        sources.append(item.url)
    activity.extra_sources = sources
    item.status = "approved"
    item.activity_id = activity.id
    log_action(
        db, admin, "crawl.merge", target_type="activity", target_id=activity.id,
        detail=f"草稿 {item.id} 合并：{item.url}"[:400],
    )
    db.commit()
    db.refresh(activity)
    return ActivityOut.model_validate(activity)


@router.post("/crawl-items/{item_id}/ignore", response_model=CrawlItemOut)
def ignore_crawl_item(
    item_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CrawlItemOut:
    item = db.get(CrawlItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="草稿不存在")
    log_action(db, admin, "crawl.ignore", target_type="crawl_item", target_id=item.id, detail=item.title[:200])
    return CrawlItemOut.model_validate(ignore_item(db, item))
