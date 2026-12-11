"""数字图书馆 (JHLibrary) Python 客户端。

针对 S918P 学习机内置“数字图书馆”应用 (com.sunteam.library / JHLibrary.apk)
逆向实现的完整功能客户端，支持：

* 电子书 / 音频 / 视频课程 / 有声专辑 的分类浏览、列表、详情与章节；
* 全文检索；
* 资讯 (通知 / 服务信息 / 图书馆消息)；
* 用户账户 (登录 / 注册 / 找回密码 / 修改密码)；
* 收藏、书签、阅读历史；
* 全部内容 (视频课程 MP4、音频 MP3、电子书章节、专辑音频、封面、资讯) 的下载；
* 电子书章节与资讯的文本查看。

本包不依赖任何第三方库，仅使用 Python 标准库 (requests 可选，缺失时自动回退 urllib)。
"""

__version__ = "1.0.0"
__all__ = ["config", "client", "models", "utils", "api", "downloader", "cli"]
