"""数字图书馆 API 层。

封装全部已知接口 (分类/列表/详情/章节/搜索/资讯/专辑/账号/收藏/书签/历史)，
把服务器 JSON 解析成 models 中的对象。
"""

from __future__ import annotations

from typing import Optional

from . import config
from .client import ApiError, HttpClient
from .models import (AuthResult, Category, Chapter, NewsItem, Page, Resource,
                     ResourceDetail, parse_category_tree)
from .utils import html_to_text, to_int

_ITEMS = "Items"


class DigitalLibrary:
    """数字图书馆客户端。"""

    def __init__(self, timeout: int = config.DEFAULT_TIMEOUT,
                 download_dir: str = config.DEFAULT_DOWNLOAD_DIR):
        self.http = HttpClient(timeout=timeout)
        self.download_dir = download_dir
        self._token: Optional[str] = None
        self.username: Optional[str] = None

    def close(self):
        self.http.close()

    # ==================================================================
    # 底层请求
    # ==================================================================
    def _get(self, interface: str, params: dict):
        return self.http.get_json(config.CONTENT_BASE + interface, params)

    def _post_auth(self, path: str, data: dict, base: str = None) -> AuthResult:
        url = (base or config.AUTH_BASE) + path
        return AuthResult.from_json(self.http.post_json(url, data))

    # ==================================================================
    # 账号体系
    # ==================================================================
    def get_token(self) -> AuthResult:
        """获取访问令牌 (authCode=AUTHEN_ZNTSJ)。"""
        res = self._post_auth("/api/token", {"authCode": config.AUTH_CODE})
        if res.ok and res.token:
            self._token = res.token
        return res

    def login(self, account: str, password: str) -> AuthResult:
        """登录。成功后记录用户名。"""
        if not self._token:
            self.get_token()
        res = self._post_auth("/api/user/authen", {
            "token": self._token,
            "authenType": "1",
            "account": account,
            "password": password,
        })
        if res.ok:
            self.username = res.username or account
        return res

    def register(self, name: str, username: str, password: str,
                 mobile: str = "", deformity_id: str = "") -> AuthResult:
        if not self._token:
            self.get_token()
        return self._post_auth("/api/user/register", {
            "token": self._token,
            "name": name,
            "username": username,
            "password": password,
            "mobile": mobile,
            "terminalType": "10",
            "deformityid": deformity_id,
        })

    def check_account(self, account: str, name: str, type_: int = 1) -> AuthResult:
        """找回密码第一步：校验账号，返回 memberId。"""
        if not self._token:
            self.get_token()
        return self._post_auth("/api/user/check", {
            "token": self._token,
            "type": str(type_),
            "account": account,
            "name": name,
        })

    def set_password(self, member_id: str, password: str) -> AuthResult:
        if not self._token:
            self.get_token()
        return self._post_auth("/api/user/setPwd", {
            "token": self._token,
            "memberId": member_id,
            "password": password,
        })

    def validate_card(self, account: str, name: str) -> AuthResult:
        """卡号校验 (独立端口 8083)。"""
        return self._post_auth("/user/validate", {
            "type": "1", "account": account, "name": name,
        }, base=config.AUTH_VALIDATE_BASE)

    # ==================================================================
    # 分类
    # ==================================================================
    def categories(self, res_type: int) -> list[Category]:
        """获取某类资源 (音频/电子书/视频) 的分类树。"""
        if res_type == config.TYPE_ALBUM:
            return self.album_categories()
        if res_type not in config.REQ_CATEGORY:
            raise ApiError(f"不支持的资源类型: {res_type}")
        req, iface = config.REQ_CATEGORY[res_type]
        data = self._get(iface, {"requestType": req})
        return parse_category_tree(data.get(_ITEMS) or [])

    def category_name(self, res_type: int, category_code: str) -> str:
        """通过分类编码反查分类名 (用于搜索结果展示)。"""
        if res_type not in config.REQ_CATEGORY_NAME:
            return ""
        req, iface = config.REQ_CATEGORY_NAME[res_type]
        data = self._get(iface, {"requestType": req, "categoryCode": category_code})
        if isinstance(data, dict):
            return str(data.get("CategoryName") or data.get("name") or "")
        return ""

    # ==================================================================
    # 列表 / 搜索
    # ==================================================================
    def list_resources(self, res_type: int, category_code: str = "",
                       page_index: int = 1, page_size: int = config.DEFAULT_PAGE_SIZE,
                       search_word: str = "") -> Page:
        """列表 / 搜索。search_word 非空时按标题搜索。"""
        if res_type not in config.REQ_LIST:
            raise ApiError(f"不支持的资源类型: {res_type}")
        req, iface = config.REQ_LIST[res_type]
        params = {
            "requestType": req,
            "pageIndex": str(page_index),
            "pageSize": str(page_size),
        }
        if search_word:
            params["searchField"] = "Title"
            params["searchWord"] = search_word
        else:
            params["categoryCode"] = category_code
        data = self._get(iface, params)
        return self._parse_page(data)

    def list_all(self, res_type: int, category_code: str = "",
                 page_size: int = config.DEFAULT_PAGE_SIZE) -> list[Resource]:
        """自动翻页拉取某分类下的全部资源。"""
        result: list[Resource] = []
        page_index = 1
        while True:
            page = self.list_resources(res_type, category_code, page_index, page_size)
            result.extend(page.items)
            if page.is_last_page or page_index >= page.page_count or not page.items:
                break
            page_index += 1
        return result

    def search(self, keyword: str, res_type: Optional[int] = None,
               page_index: int = 1, page_size: int = config.DEFAULT_PAGE_SIZE) -> Page:
        """搜索。res_type=None 表示在 电子书+音频+视频 中同时搜索。"""
        types = ([res_type] if res_type else
                 [config.TYPE_EBOOK, config.TYPE_AUDIO, config.TYPE_VIDEO])
        merged = Page()
        for t in types:
            page = self.list_resources(t, search_word=keyword,
                                       page_index=page_index, page_size=page_size)
            for r in page.items:
                r.res_type = t
            merged.items.extend(page.items)
            merged.page_count = max(merged.page_count, page.page_count)
            merged.item_count += page.item_count
            merged.raw.setdefault(t, page.raw)
        return merged

    @staticmethod
    def _parse_page(data: dict) -> Page:
        items = data.get(_ITEMS) if isinstance(data, dict) else None
        out = Page(
            page_index=to_int(data.get("PageIndex")),
            page_count=to_int(data.get("PageCount")),
            item_count=to_int(data.get("ItemCount")),
            is_last_page=bool(data.get("IsLastPage", True)),
            raw=data,
        )
        if isinstance(items, list):
            out.items = [Resource.from_json(x) for x in items if isinstance(x, dict)]
        return out

    # ==================================================================
    # 详情 / 章节
    # ==================================================================
    def detail(self, res_type: int, db_code: str, sys_id: str) -> ResourceDetail:
        """获取资源详情与章节列表。"""
        if res_type not in config.REQ_DETAIL:
            raise ApiError(f"不支持的资源类型: {res_type}")
        req, iface = config.REQ_DETAIL[res_type]
        params = {"requestType": req, "dbCode": db_code}
        if res_type == config.TYPE_EBOOK:
            params["Identifier"] = sys_id
        else:
            params["sysid"] = sys_id
        data = self._get(iface, params)
        if res_type == config.TYPE_AUDIO:
            return self._parse_audio_detail(data)
        if res_type == config.TYPE_VIDEO:
            return self._parse_video_detail(data)
        return self._parse_ebook_detail(data)

    def _parse_ebook_detail(self, data: dict) -> ResourceDetail:
        items = data.get(_ITEMS) or []
        first = items[0] if isinstance(items, list) and items else {}
        chapters: list[Chapter] = []
        def walk(nodes, out):
            for n in (nodes or []):
                if not isinstance(n, dict):
                    continue
                ch = Chapter(
                    index=to_int(n.get("ChapterIndex")),
                    title=str(n.get("ChapterName") or ""),
                    content=str(n.get("Content") or ""),
                    raw=n,
                )
                out.append(ch)
                walk(n.get("ChapterList"), out)
        walk(first.get("ChapterList"), chapters)
        return ResourceDetail(
            title=str(first.get("Title") or ""),
            author=str(first.get("Author") or ""),
            publisher=str(first.get("Publisher") or ""),
            key_words=str(first.get("KeyWords") or ""),
            abstract=str(first.get("Abstract") or ""),
            image_url=str(first.get("ImageUrl") or ""),
            chapters=chapters,
            raw=data,
        )

    def _parse_audio_detail(self, data: dict) -> ResourceDetail:
        sub = data.get("SubItemList")
        if isinstance(sub, list) and sub:
            chapters = [self._parse_chapter(n, "audio") for n in sub if isinstance(n, dict)]
        else:  # 单个音频 (无子集)
            chapters = [self._parse_chapter(data, "audio")]
        return ResourceDetail(
            title=str(data.get("Title") or ""),
            abstract=str(data.get("Abstract") or ""),
            image_url=str(data.get("ImageUrl") or ""),
            chapters=chapters,
            raw=data,
        )

    def _parse_video_detail(self, data: dict) -> ResourceDetail:
        items = data.get(_ITEMS) or []
        first = items[0] if isinstance(items, list) and items else {}
        sub = first.get("SubItemList")
        chapters = ([self._parse_chapter(n, "video") for n in sub if isinstance(n, dict)]
                    if isinstance(sub, list) else [])
        return ResourceDetail(
            title=str(first.get("Title") or ""),
            author=str(first.get("Speaker") or ""),
            key_words=str(first.get("KeyWords") or ""),
            abstract=str(first.get("Abstract") or ""),
            image_url=str(first.get("ImageUrl") or ""),
            chapters=chapters,
            raw=data,
        )

    @staticmethod
    def _parse_chapter(n: dict, kind: str) -> Chapter:
        return Chapter(
            index=to_int(n.get("ChapterIndex") or n.get("singleIndex")),
            title=str(n.get("Title") or n.get("singleTitle") or ""),
            abstract=str(n.get("Abstract") or ""),
            audio_url=str(n.get("AudioUrl") or ""),
            video_url=str(n.get("VideoUrl") or ""),
            srt_url=str(n.get("SrtUrl") or ""),
            srt_text_url=str(n.get("SrtTextUrl") or ""),
            download_url=str(n.get("DownloadUrl") or ""),
            image_url=str(n.get("ImageUrl") or ""),
            single_id=str(n.get("singleId") or ""),
            duration=to_int(n.get("duration")),
            play_url_low=str(n.get("playUrlLowBr") or ""),
            play_url_high=str(n.get("playUrlHihgBr") or ""),
            raw=n,
        )

    # ==================================================================
    # 电子书章节正文
    # ==================================================================
    def ebook_chapter_html(self, identifier: str, chapter_index) -> str:
        """获取电子书某章正文 (原始 HTML)。"""
        data = self._get(config.INTERFACE_EBOOK, {
            "requestType": "GetChapterContent",
            "Identifier": identifier,
            "chapterIndex": str(chapter_index),
        })
        items = data.get(_ITEMS) or []
        text = ""
        for it in items:
            if not isinstance(it, dict):
                continue
            for ch in (it.get("ChapterList") or []):
                if isinstance(ch, dict):
                    text += str(ch.get("Content") or "")
        return text

    def ebook_chapter_text(self, identifier: str, chapter_index) -> str:
        return html_to_text(self.ebook_chapter_html(identifier, chapter_index))

    # ==================================================================
    # 资讯
    # ==================================================================
    def news(self, column: int = 0, page_index: int = 1,
             page_size: int = config.DEFAULT_PAGE_SIZE) -> list[NewsItem]:
        """资讯。column: 0=通知 1=服务信息 2=图书馆消息。"""
        db_code = config.INFO_COLUMNS.get(column, config.INFO_COLUMNS[0])[0]
        data = self._get(config.INTERFACE_INFO, {
            "requestType": "GetDataList",
            "pageIndex": str(page_index),
            "pageSize": str(page_size),
            "orderField": "pubTime",
            "orderDirection": "desc",
            "dbCode": db_code,
        })
        items = data.get(_ITEMS) or []
        return [NewsItem.from_json(x) for x in items if isinstance(x, dict)]

    # ==================================================================
    # 有声专辑 (YGYT)
    # ==================================================================
    def album_categories(self) -> list[Category]:
        """专辑分类 (翻页拉取，与原应用一致)。"""
        result: list[Category] = []
        for i in range(1, config.MAX_ALBUM_PAGES + 1):
            data = self._get(config.INTERFACE_ALBUM, {
                "requestType": "GetAlbumAlbumCategoryList",
                "pageIndex": str(i),
            })
            rows = data.get("rows") if isinstance(data, dict) else None
            if not rows:
                break
            result.extend(parse_category_tree(
                rows, key_code="categoryId", key_name="categoryTitle",
                key_type="", key_items="childCategoryList"))
        return result

    def album_list(self, tag_id: str, max_items: int = config.MAX_ALBUM_ITEMS) -> list[dict]:
        """某专辑分类下的专辑列表 (返回原始 dict)。"""
        result: list[dict] = []
        for i in range(1, config.MAX_ALBUM_PAGES + 1):
            data = self._get(config.INTERFACE_ALBUM, {
                "requestType": "GetAlbumList",
                "pageIndex": str(i),
                "tagId": str(tag_id),
                "sortRule": "1",
            })
            rows = data.get("rows") if isinstance(data, dict) else None
            if not rows:
                break
            for row in rows:
                if isinstance(row, dict) and to_int(row.get("pubState", -1)) == 1:
                    result.append(row)
            if len(result) >= max_items:
                break
        return result

    def album_detail(self, album_id: str) -> ResourceDetail:
        """专辑详情 (含单集列表)。"""
        chapters: list[Chapter] = []
        title = ""
        abstract = ""
        for i in range(1, config.MAX_ALBUM_PAGES + 1):
            data = self._get(config.INTERFACE_ALBUM, {
                "requestType": "GetAlbumDetails",
                "pageIndex": str(i),
                "albumId": str(album_id),
                "sortType": "1",
                "singleId": "0",
            })
            arr = data.get("data") if isinstance(data, dict) else None
            if not isinstance(arr, list) or not arr:
                break
            first = arr[0] if isinstance(arr[0], dict) else {}
            if not title:
                title = str(first.get("albumTitle") or "")
                abstract = str(first.get("textLongDesc") or "")
            singles = first.get("singleList") or []
            for s in singles:
                if isinstance(s, dict):
                    chapters.append(self._parse_chapter(s, "album"))
        return ResourceDetail(title=title, abstract=abstract, chapters=chapters, raw={})

    # ==================================================================
    # 收藏 / 书签 / 历史 (需要 userName)
    # ==================================================================
    @staticmethod
    def _json_obj(pairs: dict) -> str:
        import json
        return json.dumps(pairs, ensure_ascii=False)

    def _require_user(self) -> str:
        if not self.username:
            raise ApiError("该功能需要先登录")
        return self.username

    def add_favorite(self, res_type: int, title: str, db_code: str, sys_id: str,
                     category_full_name: str) -> AuthResult:
        user = self._require_user()
        data = self._get(config.INTERFACE_COLLECT, {
            "requestType": "AddCollect",
            "jsonObj": self._json_obj({
                "UserName": user, "Title": title, "DbCode": db_code,
                "SysId": sys_id, "CategoryFullName": category_full_name,
                "ResType": str(res_type),
            }),
        })
        return AuthResult.from_json(data) if isinstance(data, dict) else AuthResult(ok=False)

    def favorites(self) -> list[dict]:
        user = self._require_user()
        data = self._get(config.INTERFACE_COLLECT, {
            "requestType": "SearchCollect",
            "jsonObj": self._json_obj({"UserName": user}),
        })
        return data.get(_ITEMS) or [] if isinstance(data, dict) else []

    def history(self, page_index: int = 1, page_size: int = 50) -> list[dict]:
        user = self._require_user()
        data = self._get(config.INTERFACE_HISTORY, {
            "requestType": "SearchHistory",
            "jsonObj": self._json_obj({"UserName": user}),
            "pageSize": str(page_size),
            "pageIndex": str(page_index),
        })
        return data.get(_ITEMS) or [] if isinstance(data, dict) else []

    def bookmarks(self, book_id: str) -> list[dict]:
        user = self._require_user()
        data = self._get(config.INTERFACE_BOOKMARK, {
            "requestType": "GetBookmarks",
            "jsonObj": self._json_obj({"UserName": user, "BookId": book_id}),
        })
        return data.get(_ITEMS) or [] if isinstance(data, dict) else []

    def add_bookmark(self, book_id: str, chapter_index: str, chapter_title: str,
                     percent: str, mark_name: str = "") -> dict:
        user = self._require_user()
        data = self._get(config.INTERFACE_BOOKMARK, {
            "requestType": "AddBookmark",
            "jsonObj": self._json_obj({
                "UserName": user, "BookId": book_id, "Begin": "",
                "ChapterIndex": chapter_index, "ChapterTitle": chapter_title,
                "MarkName": mark_name, "Percent": percent,
            }),
        })
        return data if isinstance(data, dict) else {}

    def add_history(self, title: str, db_code: str, sys_id: str, res_type: str,
                    book_title: str = "", cover_url: str = "") -> dict:
        user = self._require_user()
        data = self._get(config.INTERFACE_HISTORY, {
            "requestType": "AddHistory",
            "jsonObj": self._json_obj({
                "UserName": user, "Title": title, "DbCode": db_code,
                "SysId": sys_id, "ResType": res_type, "CategoryCode": "",
                "LastChapterIndex": "", "EnterPoint": "", "BookTitle": book_title,
                "CoverUrl": cover_url, "Percent": "", "CategoryFullName": "",
            }),
        })
        return data if isinstance(data, dict) else {}
