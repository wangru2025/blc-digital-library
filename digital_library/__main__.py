"""支持 `python -m digital_library` 启动。"""

from .cli import run

if __name__ == "__main__":
    raise SystemExit(run())
