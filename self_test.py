#!/usr/bin/env python3
"""数字图书馆客户端自测脚本。

对真实服务器 (blc.org.cn / 114.247.63.166) 做端到端验证，
覆盖：认证令牌、分类、列表、搜索、详情、章节正文、资讯、专辑，
以及媒体 URL 可达性与一次真实下载。

用法：
    python self_test.py                # 全部测试 (不含大文件下载)
    python self_test.py --download     # 额外真实下载一个媒体文件
"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from digital_library import config
from digital_library.api import DigitalLibrary
from digital_library.client import ApiError
from digital_library.downloader import DownloadManager
from digital_library.utils import format_size


class Reporter:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.skipped = 0

    def ok(self, msg):
        self.passed += 1
        print(f"  [PASS] {msg}")

    def fail(self, msg):
        self.failed += 1
        print(f"  [FAIL] {msg}")

    def skip(self, msg):
        self.skipped += 1
        print(f"  [SKIP] {msg}")

    def section(self, msg):
        print(f"\n=== {msg} ===")

    def summary(self):
        print("\n" + "=" * 56)
        print(f"  通过 {self.passed}   失败 {self.failed}   跳过 {self.skipped}")
        print("=" * 56)
        return 0 if self.failed == 0 else 1


def main() -> int:
    do_download = "--download" in sys.argv
    rep = Reporter()
    api = DigitalLibrary(download_dir=os.path.join(tempfile.gettempdir(), "dl_selftest"))
    dl = DownloadManager(api, api.download_dir)

    try:
        # ------------------------------------------------------------------
        rep.section("认证令牌 (114.247.63.166:8081)")
        try:
            r = api.get_token()
            if r.ok and r.token:
                rep.ok(f"获取 Token 成功 (len={len(r.token)})")
            else:
                rep.fail(f"获取 Token 失败: {r.message}")
        except ApiError as e:
            rep.fail(f"Token 请求异常: {e}")

        # ------------------------------------------------------------------
        rep.section("分类")
        cat_checks = [(config.TYPE_EBOOK, "电子书"), (config.TYPE_VIDEO, "视频课程"),
                      (config.TYPE_AUDIO, "音频")]
        for t, name in cat_checks:
            try:
                cats = api.categories(t)
                if cats:
                    rep.ok(f"{name}分类: {len(cats)} 个一级分类, 首个='{cats[0].name}'")
                else:
                    rep.fail(f"{name}分类为空")
            except ApiError as e:
                rep.fail(f"{name}分类异常: {e}")

        try:
            album_cats = api.album_categories()
            if album_cats:
                rep.ok(f"有声专辑分类: {len(album_cats)} 个, 首个='{album_cats[0].name}'")
            else:
                rep.fail("有声专辑分类为空")
        except ApiError as e:
            rep.fail(f"有声专辑分类异常: {e}")

        # ------------------------------------------------------------------
        rep.section("列表")
        list_checks = [
            (config.TYPE_EBOOK, "DZTS01", "电子书列表"),
            (config.TYPE_VIDEO, "SPZY0101", "视频列表"),
            (config.TYPE_AUDIO, "YP21", "音频列表"),
        ]
        first_res = {}
        for t, code, name in list_checks:
            try:
                pg = api.list_resources(t, code, page_size=5)
                if pg.items:
                    rep.ok(f"{name} [{code}]: {pg.item_count} 条, 首个='{pg.items[0].title}'")
                    first_res[t] = pg.items[0]
                else:
                    rep.fail(f"{name} [{code}] 无数据")
            except ApiError as e:
                rep.fail(f"{name} 异常: {e}")

        # ------------------------------------------------------------------
        rep.section("搜索")
        try:
            page = api.search("道德")
            if page.items:
                rep.ok(f"搜索 '道德': {page.item_count} 条, 首个='{page.items[0].title}'")
            else:
                rep.fail("搜索无结果")
        except ApiError as e:
            rep.fail(f"搜索异常: {e}")

        # ------------------------------------------------------------------
        rep.section("详情 / 章节 / 正文")
        # 电子书
        try:
            detail = api.detail(config.TYPE_EBOOK, "EBOOK", "Ba202100186")
            if detail.chapters:
                rep.ok(f"电子书详情: '{detail.title}' {len(detail.chapters)} 章")
                text = api.ebook_chapter_text("Ba202100186", detail.chapters[0].index)
                if text:
                    rep.ok(f"电子书正文 (第1章): {len(text)} 字")
                else:
                    rep.fail("电子书正文为空")
            else:
                rep.fail("电子书详情无章节")
        except ApiError as e:
            rep.fail(f"电子书详情异常: {e}")

        # 视频
        try:
            vdetail = api.detail(config.TYPE_VIDEO, "VIDEO1", "1845")
            if vdetail.chapters:
                url = vdetail.chapters[0].media_url
                rep.ok(f"视频详情: '{vdetail.title}' {len(vdetail.chapters)} 集, "
                       f"首集URL={'有' if url else '无'}")
                if url:
                    probe = _probe_range(url)
                    rep.ok(f"视频媒体可达性: {probe}") if probe.startswith("OK") \
                        else rep.fail(f"视频媒体不可达: {probe}")
            else:
                rep.fail("视频详情无章节")
        except ApiError as e:
            rep.fail(f"视频详情异常: {e}")

        # 音频
        try:
            adetail = api.detail(config.TYPE_AUDIO, "SOUND1", "7958")
            if adetail.chapters:
                url = adetail.chapters[0].media_url
                rep.ok(f"音频详情: '{adetail.title}' {len(adetail.chapters)} 集, "
                       f"首集URL={'有' if url else '无'}")
            else:
                rep.fail("音频详情无章节")
        except ApiError as e:
            rep.fail(f"音频详情异常: {e}")

        # ------------------------------------------------------------------
        rep.section("资讯")
        try:
            news = api.news(0, page_size=5)
            if news:
                rep.ok(f"资讯 (通知): {len(news)} 条, 首个='{news[0].title}'")
            else:
                rep.fail("资讯为空")
        except ApiError as e:
            rep.fail(f"资讯异常: {e}")

        # ------------------------------------------------------------------
        rep.section("有声专辑")
        try:
            albums = api.album_list("15", max_items=3)
            if albums:
                aid = str(albums[0].get("albumId") or "")
                rep.ok(f"专辑列表 (tag=15): {len(albums)} 个, 首个='{albums[0].get('albumTitle')}'")
                if aid:
                    ad = api.album_detail(aid)
                    if ad.chapters:
                        rep.ok(f"专辑详情: '{ad.title}' {len(ad.chapters)} 集, "
                               f"首集URL={'有' if ad.chapters[0].media_url else '无'}")
                    else:
                        rep.fail("专辑详情无单集")
            else:
                rep.fail("专辑列表为空")
        except ApiError as e:
            rep.fail(f"专辑异常: {e}")

        # ------------------------------------------------------------------
        rep.section("封面下载 (真实下载测试)")
        try:
            cover = (first_res.get(config.TYPE_EBOOK) or {}).image_url
            if cover:
                path = dl.download_cover(cover, api.download_dir, "selftest_cover")
                if path and os.path.exists(path):
                    size = os.path.getsize(path)
                    rep.ok(f"封面下载成功: {os.path.basename(path)} ({format_size(size)})")
                else:
                    rep.fail("封面下载失败")
            else:
                rep.skip("无封面 URL 可测")
        except ApiError as e:
            rep.fail(f"封面下载异常: {e}")

        # ------------------------------------------------------------------
        if do_download:
            rep.section("真实媒体下载 (--download)")
            try:
                adetail = api.detail(config.TYPE_AUDIO, "SOUND1", "7958")
                ch = adetail.chapters[0]
                if ch.media_url:
                    path = dl.download_detail(config.TYPE_AUDIO,
                                              _single(adetail, ch), "7958")
                    p = path[0].get("path", "") if path else ""
                    if p and os.path.exists(p):
                        rep.ok(f"媒体下载成功: {os.path.basename(p)} "
                               f"({format_size(os.path.getsize(p))})")
                    else:
                        rep.fail("媒体下载失败")
                else:
                    rep.skip("无媒体 URL")
            except ApiError as e:
                rep.fail(f"媒体下载异常: {e}")
        else:
            rep.skip("真实媒体下载 (用 --download 开启)")

    finally:
        api.close()

    return rep.summary()


def _single(detail, ch):
    from digital_library.models import ResourceDetail
    d = ResourceDetail(title=detail.title, image_url=detail.image_url)
    d.chapters = [ch]
    return d


def _probe_range(url: str) -> str:
    """用 Range 头探测媒体 URL 是否可下载 (只取前 1KB，不下整文件)。"""
    try:
        import requests
        with requests.get(url, headers={"Range": "bytes=0-1023",
                                        "User-Agent": config.DEFAULT_USER_AGENT},
                          stream=True, timeout=30) as r:
            if r.status_code not in (200, 206):
                return f"HTTP {r.status_code}"
            chunk = next(r.iter_content(1024), b"")
            return f"OK ({len(chunk)} bytes)"
    except Exception as e:  # noqa: BLE001
        return f"ERR: {e}"


if __name__ == "__main__":
    raise SystemExit(main())
