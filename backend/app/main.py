"""FastAPI 应用入口：API + 前端静态页。"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIST, get_settings
from .crawler.scheduler import CrawlScheduler
from .database import SessionLocal, init_db
from .lifecycle import expire_overdue
from .reminders import ReminderScheduler
from .routers import (
    activities,
    admin_crawler,
    admin_enrollments,
    admin_misc,
    admin_users,
    auth,
    campus,
    chat,
    enrollments,
    intents,
    notifications,
)
from .seed import seed_all

settings = get_settings()
crawl_scheduler = CrawlScheduler(settings)
reminder_scheduler = ReminderScheduler(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_all(db)
        expire_overdue(db)
    crawl_scheduler.start()
    reminder_scheduler.start()
    try:
        yield
    finally:
        crawl_scheduler.stop()
        reminder_scheduler.stop()


app = FastAPI(title="校小智 API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(activities.router)
app.include_router(campus.router)
app.include_router(chat.router)
app.include_router(admin_crawler.router)
app.include_router(intents.router)
app.include_router(notifications.router)
app.include_router(enrollments.router)
app.include_router(admin_users.router)
app.include_router(admin_enrollments.router)
app.include_router(admin_misc.router)


@app.get("/api/health", tags=["system"])
def health() -> dict:
    return {
        "status": "ok",
        "school": settings.school_name,
        "campus": settings.campus_name,
        "model": settings.llm_model,
        "llm_configured": bool(settings.llm_api_key),
    }


@app.get("/api/config", tags=["system"])
def config() -> dict:
    return {
        "school": settings.school_name,
        "campus": settings.campus_name,
        "model": settings.llm_model,
        "walking_speed": settings.walking_speed_m_per_min,
        "llm_configured": bool(settings.llm_api_key),
    }


if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="接口不存在")
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def placeholder() -> dict:
        return {"message": "前端尚未构建，请在 frontend 目录执行 npm install && npm run build"}
