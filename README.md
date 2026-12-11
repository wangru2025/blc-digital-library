# 数字图书馆客户端 (Digital Library Client)

针对某学习机内置“数字图书馆”应用的 HTTP 接口实现的 Python 客户端，
支持电子书、音频、**视频课程**、有声专辑、资讯的浏览 / 搜索 / 查看 / 下载，
以及账号登录、收藏、书签、阅读历史。

纯标准库实现（`requests` 可选），**不依赖任何第三方库即可运行**。

## 功能

- 电子书 / 音频 / **视频课程** / 有声专辑 的分类浏览与列表（自动翻页拉全量）
- 标题全文搜索（跨 电子书 + 音频 + 视频）
- 资源详情与章节查看，电子书正文（HTML → 纯文本）查看
- **视频课程（MP4 + 字幕）、音频、电子书章节、专辑音频、封面、资讯** 的下载与保存
- HTTP Range 多线程分片下载，突破服务器单连接限速
- 断点续传（`.part` 临时文件 + `Range`）
- 账号：登录 / 注册 / 找回密码 / 修改密码
- 收藏 / 书签 / 阅读历史

## 安装

需要 Python 3.8+。

```bash
python -m pip install requests   # 可选；缺失时自动回退标准库 urllib
```

## 使用

### 交互式

```bash
python main.py
```

主菜单包含：浏览电子书 / 音频 / 视频课程 / 有声专辑 / 搜索 / 资讯 / 账户管理。

### 命令行

```bash
python main.py --categories video                    # 列出视频课程分类
python main.py --list video SPZY0116                 # 列出某分类下的资源
python main.py --search 道德经                        # 搜索
python main.py --detail video VIDEO1 1845            # 查看资源详情(集列表)
python main.py --detail video VIDEO1 1845 --download # 下载整个视频课程
python main.py --threads 16 --detail ebook EBOOK Ba202100186 --download
python main.py --news                                # 查看资讯
```

> 资源类型 `audio/ebook/video/album`；`--detail` 需 `DBCODE SYSID`
> （视频=`VIDEO1`、音频=`SOUND1`、电子书=`EBOOK`）。

下载目录结构：

```
<下载目录>/
├── 视频课程/<标题>/001_...mp4, cover.jpg
├── 音频/<标题>/001_...mp3
├── 电子书/<标题>/001_...html + .txt, cover.jpg
├── 有声专辑/<标题>/001_...mp3
└── 资讯/<栏目>/<日期>_<标题>.txt
```

## 目录结构

```
.
├── main.py                 # 入口
├── self_test.py            # 自测脚本
├── README.md
└── digital_library/
    ├── __init__.py
    ├── config.py           # 服务器地址 / 常量
    ├── client.py           # HTTP 客户端 (requests 优先, urllib 回退, 断点续传)
    ├── models.py           # 数据模型
    ├── utils.py            # HTML→文本 / 文件名清洗 / 格式化
    ├── api.py              # API 层 (全部接口 + 解析)
    ├── downloader.py       # 下载管理 (进度 / 章节 / 封面 / 资讯)
    ├── cli.py              # 交互式 CLI + 命令行参数
    └── __main__.py         # python -m digital_library
```

## 自测

```bash
python self_test.py             # 端到端测试
python self_test.py --download  # 额外真实下载一个媒体文件
```

## 说明

- 目标服务器对**单条 TCP 连接限速**（约 55~150 KB/s），故媒体下载默认使用
  **8 线程 Range 分片**（实测约 350 KB/s，6 倍以上提速），可用 `--threads N` 调整。
- 接口地址与常量集中在 `digital_library/config.py`，可自行修改。

## 免责声明

本项目仅用于**学习与技术研究**。内容版权归原平台及相关权利人所有，
请勿用于任何侵犯著作权或违反服务条款的用途，仅在合法授权范围内使用。
