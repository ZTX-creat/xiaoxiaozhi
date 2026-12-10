"""抓取学校通知列表页和详情页。

只处理公开页面，不做登录态、不绕验证码。XPath 按站点默认规则，可在数据源里覆盖。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse

import requests
from lxml import html

DEFAULT_ITEM_XPATH = "//li[contains(@class,'item')]"
DEFAULT_LINK_XPATH = ".//h2[contains(@class,'title')]/a"
DEFAULT_META_XPATH = ".//*[contains(@class,'category')]"
DEFAULT_DETAIL_TITLE_XPATH = "//h1[contains(@class,'content-title')]"
DEFAULT_DETAIL_BODY_XPATH = "//div[contains(@class,'art-content')]"

DATE_PATTERN = re.compile(r"(\d{4})\s*[-./年]\s*(\d{1,2})\s*[-./月]\s*(\d{1,2})")
AUTHOR_PATTERN = re.compile(r"作者\s*[:：]\s*([^\s|｜]{1,20})")
_SPACES = re.compile(r"\s+")


class FetchError(RuntimeError):
    """抓取失败（网络、状态码、超时）。"""


@dataclass
class ListEntry:
    url: str
    title: str
    published_at: date | None
    category: str = ""


def fetch_html(url: str, *, user_agent: str, timeout: float = 20.0) -> str:
    try:
        response = requests.get(
            url,
            headers={"User-Agent": user_agent, "Accept-Language": "zh-CN,zh;q=0.9"},
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise FetchError(f"{type(exc).__name__}: {exc}") from exc
    # 学校站点多数没在响应头里写对编码，用实际内容猜
    response.encoding = response.apparent_encoding or response.encoding or "utf-8"
    return response.text


def normalize(text: str) -> str:
    return _SPACES.sub(" ", str(text or "")).strip()


def find_date(text: str) -> date | None:
    match = DATE_PATTERN.search(str(text or ""))
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def _site_of(host: str) -> str:
    return ".".join((host or "").split(".")[-2:])


def parse_list(
    page: str,
    base_url: str,
    *,
    item_xpath: str = "",
    link_xpath: str = "",
    meta_xpath: str = "",
    limit: int = 20,
) -> list[ListEntry]:
    doc = html.fromstring(page)
    nodes = doc.xpath(item_xpath or DEFAULT_ITEM_XPATH)
    entries: list[ListEntry] = []
    seen: set[str] = set()
    base_site = _site_of(urlparse(base_url).hostname or "")

    for node in nodes:
        links = node.xpath(link_xpath or DEFAULT_LINK_XPATH)
        if not links:
            continue
        anchor = links[0]
        href = (anchor.get("href") or "").strip()
        if not href:
            continue
        url = requests.compat.urljoin(base_url, href)
        # 列表里偶尔会有转载的外站链接，只保留本校站点
        if base_site and _site_of(urlparse(url).hostname or "") != base_site:
            continue
        if url in seen:
            continue
        title = normalize(anchor.get("title") or "".join(anchor.itertext()))
        if not title:
            continue
        meta = ""
        meta_nodes = node.xpath(meta_xpath or DEFAULT_META_XPATH)
        if meta_nodes:
            meta = normalize("".join(meta_nodes[0].itertext()))
        entries.append(ListEntry(url=url, title=title, published_at=find_date(meta), category=meta))
        seen.add(url)
        if len(entries) >= limit:
            break

    return entries


def _largest_text_block(doc) -> str:
    best = ""
    for node in doc.xpath("//div|//article|//section"):
        text = normalize("".join(node.itertext()))
        if 80 < len(text) < 6000 and len(text) > len(best):
            best = text
    return best


def parse_detail(
    page: str,
    *,
    title_xpath: str = "",
    body_xpath: str = "",
) -> dict:
    doc = html.fromstring(page)
    for bad in doc.xpath("//script|//style|//noscript"):
        parent = bad.getparent()
        if parent is not None:
            parent.remove(bad)

    title = ""
    title_nodes = doc.xpath(title_xpath or DEFAULT_DETAIL_TITLE_XPATH)
    if title_nodes:
        title = normalize("".join(title_nodes[0].itertext()))
    if not title:
        page_title = doc.xpath("string(//title)")
        title = normalize(page_title.split("_")[0])

    body = ""
    body_nodes = doc.xpath(body_xpath or DEFAULT_DETAIL_BODY_XPATH)
    if body_nodes:
        body = normalize("".join(body_nodes[0].itertext()))
    if len(body) < 80:
        body = _largest_text_block(doc)

    body_nodes_all = doc.xpath("//body")
    full_text = normalize("".join(body_nodes_all[0].itertext())) if body_nodes_all else body

    author_match = AUTHOR_PATTERN.search(full_text)
    author = author_match.group(1).strip() if author_match else ""
    if author in {"操作", "编辑", "审核"}:
        author = ""

    return {
        "title": title,
        "body": body[:8000],
        "author": author,
        "published_at": find_date(full_text[:600]),
        "url": "",
    }
