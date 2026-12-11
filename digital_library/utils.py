"""通用工具函数：HTML 转文本、文件名清洗、进度格式化。"""

from __future__ import annotations

import re
import html as _html
from html.parser import HTMLParser

_INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MULTI_SPACE = re.compile(r"[ \t]+")
_MULTI_NL = re.compile(r"\n{3,}")
_TAG_STRIP = re.compile(r"<[^>]+>")


class _TextExtractor(HTMLParser):
    """将 HTML 片段转换为可读纯文本 (块级标签换行)。"""

    _BLOCK = {
        "p", "div", "br", "li", "ul", "ol", "tr", "table", "section",
        "h1", "h2", "h3", "h4", "h5", "h6", "article", "header", "footer",
        "blockquote", "pre",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str) -> str:
    """把 HTML 转成纯文本。空/None 输入返回空串。"""
    if not value:
        return ""
    text = _TAG_STRIP.sub("", str(value))          # 兜底：直接去标签
    parser = _TextExtractor()
    try:
        parser.feed(str(value))
        text = "".join(parser.parts)
    except Exception:
        pass
    text = _html.unescape(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _MULTI_SPACE.sub(" ", text)
    lines = [ln.strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


def sanitize_filename(name: str, max_len: int = 120) -> str:
    """清洗为 Windows 安全的文件名/目录名。"""
    name = str(name).strip()
    name = _INVALID_FS_CHARS.sub("_", name)
    name = name.rstrip(". ")
    name = name or "未命名"
    if len(name) > max_len:
        # 保留扩展名
        root, dot, ext = name.rpartition(".")
        if dot and len(ext) <= 10:
            keep = max_len - len(ext) - 1
            name = root[:keep] + "." + ext
        else:
            name = name[:max_len]
    return name.rstrip(". ")


def safe_join(base: str, *parts: str) -> str:
    """拼接路径并对每一段做清洗。"""
    import os
    path = os.path.abspath(base)
    for part in parts:
        path = os.path.join(path, sanitize_filename(part))
    return path


def format_size(num: float) -> str:
    """字节数 -> 人类可读。"""
    num = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{num:.1f} {unit}" if unit != "B" else f"{int(num)} B"
        num /= 1024
    return f"{num:.1f} TB"


def to_int(value, default: int = 0) -> int:
    """把 JSON 中可能是字符串的数字安全转 int。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def ellipsis(text: str, width: int = 60) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[: width - 1] + "..."
