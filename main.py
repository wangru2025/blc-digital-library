#!/usr/bin/env python3
"""数字图书馆 (JHLibrary / S918P) 客户端入口。

直接运行 `python main.py` 进入交互式菜单，
或使用命令行参数进行批量操作 (见 --help)。
"""

import sys
import os

# 确保能以脚本方式直接运行 (无需安装包)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from digital_library.cli import run  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(run())
