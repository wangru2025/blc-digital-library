"""下载管理：把 API 拿到的内容落到磁盘，带进度与汇总。

支持的下载类型：
* 视频课程 -> 各集 MP4 (含字幕 SRT，如有)；
* 音频     -> 各集 MP3；
* 电子书   -> 各章 HTML + TXT；
* 有声专辑 -> 各集音频 (高清优先)；
* 封面图 / 资讯 等。
"""

from __future__ import annotations

import os
import sys
import time
from typing import Optional

from . import config
from .api import DigitalLibrary
from .client import ApiError
from .models import Chapter, ResourceDetail
from .utils import format_size, safe_join, sanitize_filename


class ProgressBar:
    """极简文本进度条。"""

    def __init__(self, total: int = 0, width: int = 30):
        self.total = max(0, int(total))
        self.done = 0
        self.width = width
        self._last = -1.0
        self._t0 = time.time()

    def update(self, done: int, total: int = 0):
        self.done = int(done)
        if total:
            self.total = int(total)
        frac = (self.done / self.total) if self.total else 0.0
        frac = min(1.0, max(0.0, frac))
        # 限频刷新
        if time.time() - self._last < 0.08 and frac < 1.0:
            return
        self._last = time.time()
        filled = int(self.width * frac)
        bar = "#" * filled + "-" * (self.width - filled)
        speed = ""
        dt = time.time() - self._t0
        if dt > 0.5:
            speed = f"  {format_size(self.done / dt)}/s"
        total_s = format_size(self.total) if self.total else "未知"
        sys.stdout.write(
            f"\r  {bar} {frac*100:5.1f}%  {format_size(self.done)}/{total_s}{speed}   ")
        sys.stdout.flush()
        if frac >= 1.0:
            sys.stdout.write("\n")

    def finish(self):
        if self.total and self.done >= self.total:
            return
        sys.stdout.write("\n")
        sys.stdout.flush()


class DownloadManager:
    """负责把内容下载到本地。"""

    def __init__(self, api: DigitalLibrary, dest_root: str,
                 threads: int = config.DOWNLOAD_THREADS):
        self.api = api
        self.dest_root = dest_root
        self.threads = max(1, int(threads))

    # ------------------------------------------------------------------
    def _progress(self, label: str) -> ProgressBar:
        sys.stdout.write(f"  {label}: ")
        sys.stdout.flush()
        return ProgressBar()

    def _download_media(self, url: str, dest: str, label: str,
                        threads: Optional[int] = None) -> str:
        """下载单个媒体文件 (多连接分片)。"""
        if not url:
            return ""
        bar = self._progress(label)
        path = self.api.http.download(
            url, dest, resume=True,
            progress=lambda d, t: bar.update(d, t),
            threads=threads if threads is not None else self.threads,
        )
        return path

    # ------------------------------------------------------------------
    def download_cover(self, image_url: str, dest_dir: str, name: str = "cover") -> str:
        """下载封面图。"""
        if not image_url:
            return ""
        ext = ".jpg"
        lowered = image_url.lower()
        for e in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"):
            if e in lowered:
                ext = e
                break
        dest = os.path.join(dest_dir, sanitize_filename(name) + ext)
        try:
            return self._download_media(image_url, dest, "封面")
        except ApiError as e:
            print(f"    封面下载失败: {e}")
            return ""

    # ------------------------------------------------------------------
    def download_detail(self, res_type: int, detail: ResourceDetail,
                        identifier: str = "") -> list[dict]:
        """下载一个资源的全部章节，返回 [{'title','status','path'}] 汇总。"""
        safe_title = sanitize_filename(detail.title or identifier or "未命名")
        dest_dir = safe_join(self.dest_root, config.TYPE_NAMES.get(res_type, "其他"), safe_title)
        os.makedirs(dest_dir, exist_ok=True)

        if detail.image_url:
            self.download_cover(detail.image_url, dest_dir, "cover")

        summary: list[dict] = []
        total = len(detail.chapters)
        for i, ch in enumerate(detail.chapters, 1):
            name = f"{i:03d}_{sanitize_filename(ch.title or str(ch.index))}"
            try:
                if res_type == config.TYPE_EBOOK:
                    paths = self._download_ebook_chapter(ch, identifier, dest_dir, name)
                    summary.append({"title": ch.title, "status": "ok",
                                    "path": ", ".join(p for p in paths if p)})
                else:
                    url = ch.media_url
                    if not url:
                        summary.append({"title": ch.title, "status": "无链接", "path": ""})
                        continue
                    ext = self._guess_ext(url)
                    path = self._download_media(url, os.path.join(dest_dir, name + ext),
                                                f"[{i}/{total}] {ch.title or name}")
                    summary.append({"title": ch.title, "status": "ok", "path": path})
                    # 字幕
                    if res_type == config.TYPE_VIDEO and ch.srt_url:
                        self._download_media(ch.srt_url, os.path.join(dest_dir, name + ".srt"),
                                             f"    字幕 {ch.title}")
            except ApiError as e:
                summary.append({"title": ch.title, "status": f"失败: {e}", "path": ""})
        return summary

    def _download_ebook_chapter(self, ch: Chapter, identifier: str,
                                dest_dir: str, name: str) -> list[str]:
        """电子书章节：抓取正文并保存 HTML + TXT。"""
        if not identifier:
            return []
        html = self.api.ebook_chapter_html(identifier, ch.index)
        if not html:
            return []
        from .utils import html_to_text
        html_path = os.path.join(dest_dir, name + ".html")
        txt_path = os.path.join(dest_dir, name + ".txt")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(f"<h1>{ch.title}</h1>\n{html}")
        text = html_to_text(html)
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(f"{ch.title}\n\n{text}\n")
        print(f"    已保存 {os.path.basename(html_path)} / {os.path.basename(txt_path)}")
        return [html_path, txt_path]

    @staticmethod
    def _guess_ext(url: str) -> str:
        u = url.split("?")[0].lower()
        for ext in (".mp4", ".mp3", ".m4a", ".aac", ".wav", ".flac", ".srt",
                    ".vtt", ".m3u8", ".ts"):
            if ext in u:
                return ext
        return ".bin"

    # ------------------------------------------------------------------
    def save_news(self, items, dest_dir: str, column_name: str) -> list[str]:
        """保存资讯为 txt 文件。"""
        dirpath = safe_join(dest_dir, "资讯", column_name)
        os.makedirs(dirpath, exist_ok=True)
        saved = []
        for it in items:
            fn = sanitize_filename(f"{it.date}_{it.title}") + ".txt"
            path = os.path.join(dirpath, fn)
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"{it.title}\n\n{it.date}\n\n{it.content_text}\n")
            saved.append(path)
        return saved
