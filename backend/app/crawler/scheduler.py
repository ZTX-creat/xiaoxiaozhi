"""后台定时抓取：按间隔跑一遍所有启用数据源。

只在服务进程里跑一个守护线程，服务停掉就没了；提醒/采集都不依赖它才能工作，
管理员随时可以在后台点"立即抓取"。
"""

from __future__ import annotations

import logging
import threading

from ..config import Settings
from ..database import SessionLocal
from ..settings_store import get_int
from .service import run_all_sources

logger = logging.getLogger("xiaoxiaozhi.crawler")


class CrawlScheduler:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.settings.crawl_enabled or self.settings.crawl_interval_minutes <= 0:
            return
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="crawl-scheduler", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while True:
            with SessionLocal() as db:
                interval = max(
                    get_int(db, "crawl_interval_minutes", self.settings.crawl_interval_minutes), 1
                ) * 60
            if self._stop.wait(interval):
                return
            try:
                with SessionLocal() as db:
                    results = run_all_sources(db, self.settings)
                for result in results:
                    logger.info("采集 %s：%s", result.name, result.message)
            except Exception:  # noqa: BLE001
                logger.exception("定时采集失败")

    def stop(self) -> None:
        self._stop.set()
