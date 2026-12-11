"""交互式命令行界面。

用法：
    python main.py                 # 进入交互菜单
    python main.py --help          # 查看命令行参数
"""

from __future__ import annotations

import argparse
import os
import sys

from . import config
from .api import DigitalLibrary
from .client import ApiError
from .downloader import DownloadManager
from .utils import ellipsis, html_to_text, sanitize_filename


class Cli:
    def __init__(self, download_dir: str = config.DEFAULT_DOWNLOAD_DIR,
                 threads: int = config.DOWNLOAD_THREADS):
        self.api = DigitalLibrary(download_dir=download_dir)
        self.dl = DownloadManager(self.api, download_dir, threads=threads)

    # ==================================================================
    # 基础 IO
    # ==================================================================
    def _print(self, *args, **kw):
        print(*args, **kw)

    def _input(self, prompt: str = "> ") -> str:
        try:
            return input(prompt).strip()
        except (KeyboardInterrupt, EOFError):
            print()
            return ""

    def _choose(self, count: int, prompt: str = "请选择") -> int:
        """让用户从 1..count 中选择，返回 0-based 索引；-1 表示取消。"""
        if count <= 0:
            return -1
        while True:
            s = self._input(f"{prompt} (1-{count}, 回车/0 返回): ")
            if s == "" or s == "0":
                return -1
            try:
                n = int(s)
            except ValueError:
                print("  请输入数字")
                continue
            if 1 <= n <= count:
                return n - 1
            print(f"  请输入 1-{count} 之间的数字")

    def _pager(self, lines: list[str], page_size: int = 10):
        total = len(lines)
        for i in range(0, total, page_size):
            for ln in lines[i:i + page_size]:
                print(ln)
            if i + page_size < total:
                s = self._input(f"  --- {i + page_size}/{total} 已显示，回车继续 / q 停止 --- ")
                if s.lower() == "q":
                    break

    # ==================================================================
    # 展示辅助
    # ==================================================================
    @staticmethod
    def _print_categories(cats, indent: int = 0):
        for i, c in enumerate(cats, 1):
            prefix = "    " * indent + f"{i}." if indent == 0 else "    " * indent + f"- "
            info = f" ({c.record_count})" if c.record_count else ""
            print(f"{prefix}{c.name} [{c.code}]{info}")
            if c.children:
                Cli._print_categories(c.children, indent + 1)

    @staticmethod
    def _flatten_categories(cats) -> list:
        out = []
        def walk(nodes, depth):
            for c in nodes:
                c._depth = depth
                out.append(c)
                walk(c.children, depth + 1)
        walk(cats, 0)
        return out

    @staticmethod
    def _print_resources(rs):
        for i, r in enumerate(rs, 1):
            meta = f" {r.author}" if r.author else ""
            print(f"{i:>3}. {ellipsis(r.title, 40)}{meta}  [{r.db_code}/{r.sys_id}]")

    # ==================================================================
    # 浏览主流程
    # ==================================================================
    def _browse(self, res_type: int):
        name = config.TYPE_NAMES.get(res_type, "资源")
        self._print(f"\n== 浏览{name}：加载分类 ==")
        try:
            cats = self.api.categories(res_type)
        except ApiError as e:
            self._print(f"  加载失败: {e}")
            return
        if not cats:
            self._print("  无分类数据")
            return
        flat = self._flatten_categories(cats)
        for i, c in enumerate(flat, 1):
            indent = "    " * c._depth
            extra = f" ({c.record_count})" if c.record_count else ""
            print(f"{i:>3}. {indent}{c.name} [{c.code}]{extra}")
        idx = self._choose(len(flat), f"选择{name}分类")
        if idx < 0:
            return
        cat = flat[idx]

        page = 1
        while True:
            self._print(f"\n== {cat.name}：第 {page} 页 ==")
            try:
                pg = self.api.list_resources(res_type, cat.code, page)
            except ApiError as e:
                self._print(f"  加载失败: {e}")
                return
            self._print_resources(pg.items)
            if not pg.items:
                self._print("  本页无内容")
                if page == 1:
                    return
            self._print(f"\n  [第 {pg.page_index}/{max(pg.page_count,1)} 页, 共 {pg.item_count} 条]")
            s = self._input("  n=下一页 p=上一页 序号=打开 q=返回: ").strip().lower()
            if s in ("q", ""):
                return
            if s == "n":
                if not pg.is_last_page and page < pg.page_count:
                    page += 1
                else:
                    self._print("  已是最后一页")
                continue
            if s == "p":
                if page > 1:
                    page -= 1
                continue
            try:
                n = int(s)
            except ValueError:
                continue
            if 1 <= n <= len(pg.items):
                self._open_resource(res_type, pg.items[n - 1])

    def _open_resource(self, res_type: int, res: "Resource"):
        self._print(f"\n== {res.title} ==")
        for k, v in (("作者", res.author), ("出版社", res.publisher),
                     ("关键词", res.key_words), ("浏览", res.browse_count)):
            if v:
                self._print(f"  {k}: {v}")
        if res.abstract:
            self._print(f"  简介: {ellipsis(res.abstract, 120)}")
        try:
            detail = self.api.detail(res_type, res.db_code, res.sys_id)
        except ApiError as e:
            self._print(f"  加载详情失败: {e}")
            return
        self._print(f"  章节数: {len(detail.chapters)}")
        for i, ch in enumerate(detail.chapters, 1):
            dur = f" ({ch.duration}s)" if ch.duration else ""
            print(f"  {i:>3}. {ellipsis(ch.title, 44)}{dur}")

        while True:
            s = self._input("\n  a=下载全部  d=下载单章  v=查看正文 e=封面 q=返回: ").strip().lower()
            if s in ("q", ""):
                return
            if s == "a":
                self._print(f"  开始下载全部 {len(detail.chapters)} 章 ...")
                summary = self.dl.download_detail(res_type, detail, res.identifier)
                self._print_summary(summary)
                return
            if s == "e":
                self.dl.download_cover(detail.image_url, self.api.download_dir,
                                       detail.title or res.identifier)
            if s == "d":
                idx = self._choose(len(detail.chapters), "选择章节下载")
                if idx >= 0:
                    single = ResourceDetail(title=detail.title, image_url=detail.image_url)
                    single.chapters = [detail.chapters[idx]]
                    self.dl.download_detail(res_type, single, res.identifier)
            if s == "v":
                self._view_chapter(res_type, detail, res.identifier)

    def _view_chapter(self, res_type: int, detail, identifier: str):
        if res_type != config.TYPE_EBOOK or not detail.chapters:
            self._print("  仅电子书支持正文查看")
            return
        idx = self._choose(len(detail.chapters), "选择章节")
        if idx < 0:
            return
        ch = detail.chapters[idx]
        self._print(f"\n===== {ch.title} =====\n")
        try:
            text = self.api.ebook_chapter_text(identifier, ch.index)
        except ApiError as e:
            self._print(f"  读取失败: {e}")
            return
        lines = text.split("\n")
        self._pager([ellipsis(ln, 100) for ln in lines] or ["(空)"])

    def _print_summary(self, summary):
        ok = sum(1 for x in summary if x["status"] == "ok")
        self._print(f"\n  下载完成: {ok}/{len(summary)}")
        for x in summary:
            if x["status"] != "ok":
                self._print(f"    x {x['title']}: {x['status']}")

    # ==================================================================
    # 搜索
    # ==================================================================
    def _search(self):
        kw = self._input("\n请输入关键词: ")
        if not kw:
            return
        self._print("  搜索中 (电子书+音频+视频) ...")
        try:
            page = self.api.search(kw)
        except ApiError as e:
            self._print(f"  搜索失败: {e}")
            return
        self._print(f"\n== 搜索结果: {len(page.items)} 条 ==")
        self._print_resources(page.items)
        if not page.items:
            return
        idx = self._choose(len(page.items), "选择结果")
        if idx >= 0:
            self._open_resource(getattr(page.items[idx], "res_type", config.TYPE_EBOOK),
                                page.items[idx])

    # ==================================================================
    # 资讯
    # ==================================================================
    def _news(self):
        self._print("\n== 资讯 ==")
        for i, (_, name) in config.INFO_COLUMNS.items():
            print(f"  {i + 1}. {name}")
        idx = self._choose(len(config.INFO_COLUMNS), "选择栏目")
        if idx < 0:
            return
        col = list(config.INFO_COLUMNS.keys())[idx]
        try:
            items = self.api.news(col)
        except ApiError as e:
            self._print(f"  加载失败: {e}")
            return
        for i, it in enumerate(items, 1):
            print(f"{i:>3}. {ellipsis(it.title, 50)}  ({it.date})")
        n = self._choose(len(items), "选择查看")
        if n < 0:
            return
        it = items[n]
        self._print(f"\n===== {it.title} ({it.date}) =====\n")
        self._pager([ellipsis(ln, 100) for ln in it.content_text.split("\n")])
        if self._input("\n保存到本地? (y/N): ").strip().lower() == "y":
            saved = self.dl.save_news([it], self.api.download_dir,
                                      config.INFO_COLUMNS[col][1])
            for p in saved:
                self._print(f"  已保存: {p}")

    # ==================================================================
    # 账户
    # ==================================================================
    def _account(self):
        while True:
            self._print("\n== 账户管理 ==")
            status = f"已登录: {self.api.username}" if self.api.username else "未登录"
            self._print(f"  {status}")
            self._print("  1. 登录")
            self._print("  2. 注册")
            self._print("  3. 找回密码 (账号校验)")
            self._print("  4. 修改密码")
            self._print("  5. 我的收藏")
            self._print("  6. 阅读历史")
            self._print("  q. 返回")
            s = self._input("> ").strip().lower()
            if s in ("q", ""):
                return
            if s == "1":
                acc = self._input("账号: ")
                pwd = self._input("密码: ")
                try:
                    r = self.api.login(acc, pwd)
                    self._print(f"  {'成功' if r.ok else '失败'}: {r.message}")
                except ApiError as e:
                    self._print(f"  错误: {e}")
            elif s == "2":
                name = self._input("姓名: ")
                user = self._input("用户名: ")
                pwd = self._input("密码: ")
                mobile = self._input("手机号(可空): ")
                try:
                    r = self.api.register(name, user, pwd, mobile)
                    self._print(f"  {'成功' if r.ok else '失败'}: {r.message}")
                except ApiError as e:
                    self._print(f"  错误: {e}")
            elif s == "3":
                acc = self._input("账号: ")
                name = self._input("姓名: ")
                try:
                    r = self.api.check_account(acc, name)
                    self._print(f"  {'成功' if r.ok else '失败'}: {r.message} memberId={r.member_id}")
                except ApiError as e:
                    self._print(f"  错误: {e}")
            elif s == "4":
                mid = self._input("memberId: ")
                pwd = self._input("新密码: ")
                try:
                    r = self.api.set_password(mid, pwd)
                    self._print(f"  {'成功' if r.ok else '失败'}: {r.message}")
                except ApiError as e:
                    self._print(f"  错误: {e}")
            elif s == "5":
                try:
                    for x in self.api.favorites():
                        print(f"  - {x.get('Title')}")
                except ApiError as e:
                    self._print(f"  错误: {e}")
            elif s == "6":
                try:
                    for x in self.api.history():
                        print(f"  - {x.get('Title')} [{x.get('ResType')}]")
                except ApiError as e:
                    self._print(f"  错误: {e}")

    # ==================================================================
    # 主菜单
    # ==================================================================
    def main_loop(self):
        self._print("=" * 56)
        self._print("  数字图书馆客户端 (JHLibrary / S918P)")
        self._print("  内容源: blc.org.cn   账号源: 114.247.63.166")
        self._print("=" * 56)
        while True:
            self._print("\n  主菜单:")
            self._print("  1. 浏览电子书       2. 浏览音频")
            self._print("  3. 浏览视频课程     4. 浏览有声专辑")
            self._print("  5. 搜索             6. 资讯")
            self._print("  7. 账户管理         q. 退出")
            s = self._input("> ").strip().lower()
            if s in ("q", "exit", ""):
                self._print("再见！")
                break
            try:
                if s == "1":
                    self._browse(config.TYPE_EBOOK)
                elif s == "2":
                    self._browse(config.TYPE_AUDIO)
                elif s == "3":
                    self._browse(config.TYPE_VIDEO)
                elif s == "4":
                    self._browse(config.TYPE_ALBUM)
                elif s == "5":
                    self._search()
                elif s == "6":
                    self._news()
                elif s == "7":
                    self._account()
            except ApiError as e:
                self._print(f"  错误: {e}")
            except Exception as e:  # 交互式兜底，避免崩溃
                self._print(f"  异常: {e}")
        self.api.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="数字图书馆 (JHLibrary/S918P) 客户端",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python main.py                          # 交互菜单\n"
            "  python main.py --categories video        # 列出视频课程分类\n"
            "  python main.py --list video SPZY0101     # 列出某分类资源\n"
            "  python main.py --search 道德经           # 搜索\n"
            "  python main.py --detail video VIDEO1 1845 --download   # 查看并下载视频课程\n"
            "  python main.py --news                   # 查看资讯\n"
        ),
    )
    p.add_argument("--download-dir", default=config.DEFAULT_DOWNLOAD_DIR, help="下载目录")
    p.add_argument("--threads", type=int, default=config.DOWNLOAD_THREADS,
                   help=f"每个媒体文件分片下载线程数 (默认 {config.DOWNLOAD_THREADS})")
    p.add_argument("--categories", choices=["audio", "ebook", "video", "album"],
                   help="列出分类")
    p.add_argument("--list", nargs=2, metavar=("TYPE", "CODE"), help="列出分类下的资源")
    p.add_argument("--search", metavar="KW", help="关键词搜索")
    p.add_argument("--detail", nargs=3, metavar=("TYPE", "DBCODE", "SYSID"),
                   help="查看资源详情")
    p.add_argument("--download", action="store_true", help="配合 --detail 下载全部章节")
    p.add_argument("--news", action="store_true", help="查看资讯")
    return p


def run(argv=None):
    args = build_parser().parse_args(argv)
    cli = Cli(download_dir=args.download_dir, threads=args.threads)
    type_map = {"audio": config.TYPE_AUDIO, "ebook": config.TYPE_EBOOK,
                "video": config.TYPE_VIDEO, "album": config.TYPE_ALBUM}

    try:
        if args.categories:
            t = type_map[args.categories]
            for c in cli.api.categories(t):
                print(f"{c.name} [{c.code}]")
                for sub in c.children:
                    print(f"    - {sub.name} [{sub.code}]")
        elif args.list:
            t = type_map[args.list[0]]
            for r in cli.api.list_all(t, args.list[1]):
                print(f"{r.sys_id}\t{r.db_code}\t{r.title}\t{r.author}")
        elif args.search:
            page = cli.api.search(args.search)
            cli._print_resources(page.items)
        elif args.detail:
            t = type_map[args.detail[0]]
            db, sid = args.detail[1], args.detail[2]
            detail = cli.api.detail(t, db, sid)
            print(f"标题: {detail.title}")
            print(f"作者: {detail.author}  章节数: {len(detail.chapters)}")
            for i, ch in enumerate(detail.chapters, 1):
                print(f"  {i:>3}. {ch.title}")
            if args.download:
                summary = cli.dl.download_detail(t, detail, sid)
                cli._print_summary(summary)
        elif args.news:
            for i, it in enumerate(cli.api.news(0), 1):
                print(f"{i:>3}. {ellipsis(it.title, 60)}  ({it.date})")
        else:
            cli.main_loop()
    except ApiError as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1
    finally:
        cli.api.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
