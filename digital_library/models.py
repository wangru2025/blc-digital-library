"""数据模型 (dataclass)。

字段名严格对应 blc.org.cn 返回的 JSON 字段 (首字母大写)。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .utils import html_to_text, to_int


@dataclass
class Category:
    """分类节点。"""
    code: str = ""
    name: str = ""
    type: str = ""
    record_count: int = 0
    child_flag: str = ""
    children: list["Category"] = field(default_factory=list)

    @classmethod
    def from_json(cls, obj: dict, key_code="CategoryCode", key_name="CategoryName",
                  key_type="CategoryType", key_items="Items") -> "Category":
        code = obj.get(key_code) or ""
        return cls(
            code=str(code),
            name=(obj.get(key_name) or "").replace(" ", ""),
            type=str(obj.get(key_type) or ""),
            record_count=to_int(obj.get("RecordCount")),
            child_flag=str(obj.get("ChildFlag") or obj.get("childFlag") or ""),
            children=parse_category_tree(obj.get(key_items) or [], key_code, key_name,
                                         key_type, key_items),
        )


def parse_category_tree(items, key_code="CategoryCode", key_name="CategoryName",
                        key_type="CategoryType", key_items="Items") -> list[Category]:
    """递归解析分类树。"""
    out: list[Category] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict):
            out.append(Category.from_json(it, key_code, key_name, key_type, key_items))
    return out


@dataclass
class Resource:
    """列表 / 搜索结果中的资源条目。"""
    sys_id: str = ""
    identifier: str = ""
    db_code: str = ""
    title: str = ""
    author: str = ""
    publisher: str = ""
    key_words: str = ""
    abstract: str = ""
    image_url: str = ""
    url: str = ""
    download_url: str = ""
    online_view_url: str = ""
    category_code: str = ""
    data_type: str = ""
    browse_count: str = ""
    raw: dict = field(default_factory=dict)

    @classmethod
    def from_json(cls, obj: dict) -> "Resource":
        return cls(
            sys_id=str(obj.get("SysId") or ""),
            identifier=str(obj.get("Identifier") or ""),
            db_code=str(obj.get("DbCode") or ""),
            title=(obj.get("Title") or "").replace(" ", ""),
            author=str(obj.get("Author") or ""),
            publisher=str(obj.get("Publish") or ""),
            key_words=str(obj.get("KeyWords") or ""),
            abstract=str(obj.get("Abstract") or ""),
            image_url=str(obj.get("ImageUrl") or ""),
            url=str(obj.get("Url") or ""),
            download_url=str(obj.get("DownloadUrl") or ""),
            online_view_url=str(obj.get("OnlineViewUrl") or ""),
            category_code=str(obj.get("CategoryCode") or ""),
            data_type=str(obj.get("DataType") or ""),
            browse_count=str(obj.get("BrowseCount") or ""),
            raw=obj,
        )


@dataclass
class Page:
    """列表 / 搜索结果分页容器。"""
    items: list[Resource] = field(default_factory=list)
    page_index: int = 0
    page_count: int = 0
    item_count: int = 0
    is_last_page: bool = True
    raw: dict = field(default_factory=dict)


@dataclass
class Chapter:
    """章节 (音频/视频/电子书通用)。"""
    index: int = 0
    title: str = ""
    abstract: str = ""
    # 音频
    audio_url: str = ""
    # 视频
    video_url: str = ""
    srt_url: str = ""
    srt_text_url: str = ""
    # 电子书
    content: str = ""
    # 专辑
    single_id: str = ""
    duration: int = 0
    play_url_low: str = ""
    play_url_high: str = ""
    download_url: str = ""
    # 通用
    image_url: str = ""
    raw: dict = field(default_factory=dict)

    @property
    def media_url(self) -> str:
        return (self.video_url or self.audio_url or self.play_url_high
                or self.play_url_low or self.download_url or "")


@dataclass
class ResourceDetail:
    """资源详情 (含章节列表与摘要)。"""
    title: str = ""
    author: str = ""
    publisher: str = ""
    key_words: str = ""
    abstract: str = ""
    image_url: str = ""
    chapters: list[Chapter] = field(default_factory=list)
    raw: dict = field(default_factory=dict)


@dataclass
class NewsItem:
    title: str = ""
    date: str = ""
    content_html: str = ""
    content_text: str = ""

    @classmethod
    def from_json(cls, obj: dict) -> "NewsItem":
        html = str(obj.get("Content") or "")
        return cls(
            title=str(obj.get("Title") or ""),
            date=str(obj.get("PubTime") or obj.get("CreateTime") or ""),
            content_html=html,
            content_text=html_to_text(html),
        )


@dataclass
class AuthResult:
    """认证接口统一返回。"""
    ok: bool = False
    message: str = ""
    data: dict = field(default_factory=dict)
    # 便捷字段
    token: str = ""
    username: str = ""
    member_id: str = ""

    @classmethod
    def from_json(cls, obj: Optional[dict]) -> "AuthResult":
        if not isinstance(obj, dict):
            return cls(ok=False, message="服务器无响应")
        status = to_int(obj.get("status"))
        data = obj.get("data") if isinstance(obj.get("data"), dict) else {}
        return cls(
            ok=(status == 200),
            message=str(obj.get("msg") or obj.get("message") or ""),
            data=data,
            token=str(data.get("accessToken") or ""),
            username=str(data.get("username") or data.get("account") or ""),
            member_id=str(data.get("memberId") or ""),
        )
