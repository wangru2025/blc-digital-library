"""数字图书馆全局配置与常量。

所有常量均来自 JHLibrary.apk 反编译结果 (FileOperateUtils / 各类 AsyncTask)：
* 内容接口基址  -> http://www.blc.org.cn/API/{Interface}.ashx
* 认证接口基址  -> http://114.247.63.166:8081 / :8083
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# 服务器地址
# ---------------------------------------------------------------------------
CONTENT_BASE = "http://www.blc.org.cn/API/"          # 内容 (分类/列表/详情/章节/资讯/专辑)
AUTH_BASE = "http://114.247.63.166:8081"             # 账号体系 (token/login/register/...)
AUTH_VALIDATE_BASE = "http://114.247.63.166:8083"    # 卡号校验 (找回密码第一步)

# 获取访问令牌时的固定授权码
AUTH_CODE = "AUTHEN_ZNTSJ"

# ---------------------------------------------------------------------------
# 资源类型 (resType)
# ---------------------------------------------------------------------------
TYPE_AUDIO = 1        # 音频 / 有声读物
TYPE_EBOOK = 2        # 电子书
TYPE_VIDEO = 3        # 视频课程
TYPE_EBRAILLE = 4     # 电子盲文 (保留)
TYPE_ALBUM = 7        # 有声专辑 (YGYT / 阳光阅读台)

# ---------------------------------------------------------------------------
# 内容接口文件与 requestType
# ---------------------------------------------------------------------------
INTERFACE_EBOOK = "EbookInterface.ashx"
INTERFACE_AUDIO = "AudioInterface.ashx"
INTERFACE_VIDEO = "VideoInterface.ashx"
INTERFACE_BOOKMARK = "BookmarkInterface.ashx"
INTERFACE_COLLECT = "CollectInterface.ashx"
INTERFACE_HISTORY = "ReadHistoryInterface.ashx"
INTERFACE_INFO = "InformationInterface.ashx"
INTERFACE_ALBUM = "YGYTInterface.ashx"
INTERFACE_USERCHECK = "UserCheckInfo.ashx"

# 分类
REQ_CATEGORY = {
    TYPE_AUDIO: ("GetAudioCategory", INTERFACE_AUDIO),
    TYPE_EBOOK: ("GetEbookCategory", INTERFACE_EBOOK),
    TYPE_VIDEO: ("GetVideoCategory", INTERFACE_VIDEO),
}
REQ_CATEGORY_NAME = {
    TYPE_AUDIO: ("GetAudioCategoryName", INTERFACE_AUDIO),
    TYPE_EBOOK: ("GetEbookCategoryName", INTERFACE_EBOOK),
    TYPE_VIDEO: ("GetVideoCategoryName", INTERFACE_VIDEO),
}
# 列表
REQ_LIST = {
    TYPE_AUDIO: ("GetAudioDataList", INTERFACE_AUDIO),
    TYPE_EBOOK: ("GetEbookDataList", INTERFACE_EBOOK),
    TYPE_VIDEO: ("GetVideoDataList", INTERFACE_VIDEO),
}
# 详情 (章节)
REQ_DETAIL = {
    TYPE_AUDIO: ("GetAudioDetail", INTERFACE_AUDIO),
    TYPE_EBOOK: ("GetEbookDetail", INTERFACE_EBOOK),
    TYPE_VIDEO: ("GetVideoDetail", INTERFACE_VIDEO),
}

# 资讯栏目 -> dbCode
INFO_COLUMNS = {
    0: ("NOTICE", "通知公告"),
    1: ("SERVICEINFO", "服务信息"),
    2: ("LIBMESSAGE", "图书馆消息"),
}

# 资源类型 -> 中文名
TYPE_NAMES = {
    TYPE_AUDIO: "音频",
    TYPE_EBOOK: "电子书",
    TYPE_VIDEO: "视频课程",
    TYPE_EBRAILLE: "电子盲文",
    TYPE_ALBUM: "有声专辑",
}

# 数据库代码 (列表/详情返回的 dbCode 字段)
DBCODES = {
    "EBOOK": TYPE_EBOOK,
    "SOUND1": TYPE_AUDIO,
    "VIDEO1": TYPE_VIDEO,
    "YGYT": TYPE_ALBUM,
}

# ---------------------------------------------------------------------------
# HTTP 相关
# ---------------------------------------------------------------------------
DEFAULT_TIMEOUT = 30           # 普通请求超时 (秒)
DOWNLOAD_TIMEOUT = 60          # 下载连接超时 (秒)
DOWNLOAD_THREADS = 32           # 每个媒体文件的分片下载线程数 (突破单连接限速)
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 4.4; S918P) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/51.0.2704.81 Mobile Safari/537.36"
)
DEFAULT_PAGE_SIZE = 20         # 列表默认每页条数
MAX_ALBUM_PAGES = 50           # 专辑分类 / 列表最大翻页数
MAX_ALBUM_ITEMS = 5000         # 专辑单次最多累积条数 (与原应用一致)

# 默认下载目录
DEFAULT_DOWNLOAD_DIR = "downloads"
