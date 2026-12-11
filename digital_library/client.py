"""HTTP 客户端。

优先使用 requests (若可用)，否则自动回退到标准库 urllib。
提供：GET/JSON、POST/JSON、带断点续传与进度的流式下载。
"""

from __future__ import annotations

import json
import math
import os
import socket
import ssl
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from . import config

try:  # 可选依赖
    import requests  # type: ignore
    _HAS_REQUESTS = True
except Exception:  # pragma: no cover
    requests = None
    _HAS_REQUESTS = False

try:
    import urllib.request
    import urllib.error
except Exception:  # pragma: no cover
    urllib = None


class ApiError(RuntimeError):
    """API 调用失败。"""


def _headers(extra: Optional[dict] = None) -> dict:
    h = {
        "User-Agent": config.DEFAULT_USER_AGENT,
        "Accept": "application/json,text/plain,*/*",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
    }
    if extra:
        h.update(extra)
    return h


class HttpClient:
    """底层 HTTP 客户端。"""

    def __init__(self, timeout: int = config.DEFAULT_TIMEOUT):
        self.timeout = timeout
        if _HAS_REQUESTS:
            self._session = requests.Session()
            self._session.headers.update(_headers())

    # ------------------------------------------------------------------
    # GET
    # ------------------------------------------------------------------
    def get_text(self, url: str, params: Optional[dict] = None,
                 timeout: Optional[int] = None) -> str:
        t = timeout or self.timeout
        if _HAS_REQUESTS:
            try:
                r = self._session.get(url, params=params, timeout=t)
                r.raise_for_status()
                r.encoding = r.apparent_encoding or r.encoding or "utf-8"
                return r.text
            except requests.exceptions.RequestException as e:
                raise ApiError(f"GET {url} 失败: {e}") from e
        return self._urllib_get(url, params, t)

    def get_json(self, url: str, params: Optional[dict] = None,
                 timeout: Optional[int] = None):
        text = self.get_text(url, params, timeout)
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise ApiError(f"返回非 JSON 数据 ({text[:120]!r}): {e}") from e

    def get_bytes(self, url: str, params: Optional[dict] = None,
                  timeout: Optional[int] = None) -> bytes:
        t = timeout or self.timeout
        if _HAS_REQUESTS:
            try:
                r = self._session.get(url, params=params, timeout=t)
                r.raise_for_status()
                return r.content
            except requests.exceptions.RequestException as e:
                raise ApiError(f"GET {url} 失败: {e}") from e
        return self._urllib_get_bytes(url, params, t)

    # ------------------------------------------------------------------
    # POST (JSON body)
    # ------------------------------------------------------------------
    def post_json(self, url: str, data: Optional[dict] = None,
                  timeout: Optional[int] = None):
        t = timeout or self.timeout
        payload = json.dumps(data or {}).encode("utf-8")
        if _HAS_REQUESTS:
            try:
                r = self._session.post(
                    url, data=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=t,
                )
                r.raise_for_status()
                r.encoding = r.apparent_encoding or r.encoding or "utf-8"
                return json.loads(r.text)
            except requests.exceptions.RequestException as e:
                raise ApiError(f"POST {url} 失败: {e}") from e
            except json.JSONDecodeError as e:
                raise ApiError(f"返回非 JSON 数据: {e}") from e
        return self._urllib_post(url, payload, t)

    # ------------------------------------------------------------------
    # 下载 (断点续传 + 进度)
    # ------------------------------------------------------------------
    def download(self, url: str, dest: str, resume: bool = True,
                 progress: Optional[Callable[[int, int], None]] = None,
                 timeout: int = config.DOWNLOAD_TIMEOUT,
                 threads: int = 1) -> str:
        """流式下载到 dest，返回文件路径。progress(downloaded, total)。

        threads>1 时用 HTTP Range 多连接分片下载 (可突破服务器单连接限速)。
        """
        dest = os.path.abspath(dest)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if threads and threads > 1 and _HAS_REQUESTS:
            return self._threaded_download(url, dest, progress, timeout, threads)
        part = dest + ".part"
        existing = os.path.getsize(part) if (resume and os.path.exists(part)) else 0
        if _HAS_REQUESTS:
            return self._requests_download(url, dest, part, existing, progress, timeout)
        return self._urllib_download(url, dest, part, existing, progress, timeout)

    # ------------------------------------------------------------------
    # 多连接分片下载
    # ------------------------------------------------------------------
    def _content_length(self, url: str, timeout: int) -> Optional[int]:
        """通过 Range 探测远端文件总大小；失败返回 None。"""
        try:
            with self._session.get(url, headers=_headers({"Range": "bytes=0-0"}),
                                   stream=True, timeout=timeout) as r:
                if r.status_code == 206:
                    cr = r.headers.get("Content-Range", "")
                    if "/" in cr:
                        try:
                            return int(cr.rsplit("/", 1)[1])
                        except ValueError:
                            pass
                cl = r.headers.get("Content-Length")
                if cl and cl.isdigit():
                    return int(cl)
        except Exception:
            pass
        return None

    def _threaded_download(self, url, dest, progress, timeout, threads):
        total = self._content_length(url, timeout)
        if not total:
            # 不支持 Range / 无法取大小 -> 退回单连接
            return self._requests_download(url, dest, dest + ".part", 0, progress, timeout)

        # 每个分片至少 256KB，避免分片过碎
        threads = max(1, min(int(threads), 32, (total // 262144) + 1))
        chunk = math.ceil(total / threads)
        ranges = []
        for i in range(threads):
            start = i * chunk
            if start >= total:
                break
            end = min(start + chunk - 1, total - 1)
            ranges.append((i, start, end, f"{dest}.part{i}"))

        lock = threading.Lock()
        done = [0]

        def report(n: int):
            with lock:
                done[0] += n
                if progress:
                    progress(done[0], total)

        def fetch(rng):
            idx, start, end, part_path = rng
            try:
                with self._session.get(
                        url, headers=_headers({"Range": f"bytes={start}-{end}"}),
                        stream=True, timeout=timeout) as r:
                    if r.status_code not in (200, 206):
                        raise ApiError(f"分片 {idx} 下载失败 HTTP {r.status_code}")
                    with open(part_path, "wb") as f:
                        for c in r.iter_content(65536):
                            if c:
                                f.write(c)
                                report(len(c))
            except Exception as e:
                raise ApiError(f"分片 {idx} 下载失败: {e}") from e

        # 并发下载各分片
        if len(ranges) == 1:
            fetch(ranges[0])
        else:
            with ThreadPoolExecutor(max_workers=len(ranges)) as pool:
                futures = [pool.submit(fetch, rng) for rng in ranges]
                for fu in futures:
                    fu.result()  # 抛出异常则中断

        # 按序合并
        with open(dest, "wb") as out:
            for _, _, _, part_path in ranges:
                with open(part_path, "rb") as fp:
                    while True:
                        block = fp.read(1024 * 1024)
                        if not block:
                            break
                        out.write(block)
        for _, _, _, part_path in ranges:
            try:
                os.remove(part_path)
            except OSError:
                pass
        return dest

    # ------------------------------------------------------------------
    # requests 实现
    # ------------------------------------------------------------------
    def _requests_download(self, url, dest, part, existing, progress, timeout):
        headers = _headers()
        mode = "ab" if existing else "wb"
        if existing:
            headers["Range"] = f"bytes={existing}-"
        try:
            with self._session.get(url, headers=headers, stream=True,
                                   timeout=timeout) as r:
                if r.status_code == 416:  # 已下载完成
                    if os.path.exists(part):
                        os.replace(part, dest)
                    return dest
                if r.status_code not in (200, 206):
                    raise ApiError(f"下载失败 HTTP {r.status_code}: {url}")
                total = None
                if r.status_code == 206:
                    cr = r.headers.get("Content-Range", "")
                    if "/" in cr:
                        try:
                            total = int(cr.rsplit("/", 1)[1])
                        except ValueError:
                            total = None
                if total is None:
                    cl = r.headers.get("Content-Length")
                    total = int(cl) if cl and cl.isdigit() else None
                done = existing
                with open(part, mode) as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if not chunk:
                            continue
                        f.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total or 0)
        except requests.exceptions.RequestException as e:
            raise ApiError(f"下载失败: {e}") from e
        os.replace(part, dest)
        return dest

    # ------------------------------------------------------------------
    # urllib 实现 (回退)
    # ------------------------------------------------------------------
    def _urllib_request(self, url, params=None, timeout=None, data=None, headers=None):
        if params:
            from urllib.parse import urlencode
            sep = "&" if "?" in url else "?"
            url = url + sep + urlencode(params)
        req = urllib.request.Request(url, data=data, headers=_headers(headers))
        ctx = ssl.create_default_context()
        return urllib.request.urlopen(req, timeout=timeout, context=ctx)

    def _urllib_get(self, url, params, timeout):
        try:
            with self._urllib_request(url, params, timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            raise ApiError(f"GET {url} 失败: HTTP {e.code}") from e
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            raise ApiError(f"GET {url} 失败: {e}") from e
        for enc in ("utf-8", "gb18030", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "ignore")

    def _urllib_get_bytes(self, url, params, timeout):
        try:
            with self._urllib_request(url, params, timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            raise ApiError(f"GET {url} 失败: HTTP {e.code}") from e
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            raise ApiError(f"GET {url} 失败: {e}") from e

    def _urllib_post(self, url, payload, timeout):
        try:
            with self._urllib_request(url, None, timeout, data=payload,
                                      headers={"Content-Type": "application/json"}) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            raise ApiError(f"POST {url} 失败: HTTP {e.code}") from e
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            raise ApiError(f"POST {url} 失败: {e}") from e
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as e:
            raise ApiError(f"返回非 JSON 数据: {e}") from e

    def _urllib_download(self, url, dest, part, existing, progress, timeout):
        headers = {}
        if existing:
            headers["Range"] = f"bytes={existing}-"
        try:
            req = urllib.request.Request(url, headers=_headers(headers))
            ctx = ssl.create_default_context()
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                status = getattr(resp, "status", getattr(resp, "code", 200))
                if status not in (200, 206):
                    raise ApiError(f"下载失败 HTTP {status}: {url}")
                total = None
                if status == 206:
                    cr = resp.headers.get("Content-Range", "")
                    if "/" in cr:
                        try:
                            total = int(cr.rsplit("/", 1)[1])
                        except ValueError:
                            total = None
                if total is None:
                    cl = resp.headers.get("Content-Length")
                    total = int(cl) if cl and cl.isdigit() else None
                done = existing
                mode = "ab" if existing else "wb"
                with open(part, mode) as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total or 0)
        except urllib.error.HTTPError as e:
            if e.code == 416 and os.path.exists(part):
                os.replace(part, dest)
                return dest
            raise ApiError(f"下载失败: HTTP {e.code}") from e
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            raise ApiError(f"下载失败: {e}") from e
        os.replace(part, dest)
        return dest

    def close(self):
        if _HAS_REQUESTS:
            try:
                self._session.close()
            except Exception:
                pass
