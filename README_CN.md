# FantiaDL (中文修改版)
从 Fantia 粉丝俱乐部和帖子中下载媒体和其他数据。必须使用 `-c/--cookie` 参数直接提供会话 cookie，或者传递传统的 Netscape cookie 文件路径。请参阅[关于会话 Cookie](#关于会话-cookies)部分。

**这是修改后的支持配置文件和调速功能的版本。**

```text
用法: fantiadl [选项] url

位置参数:
  url                   粉丝俱乐部或帖子 URL

选项:
  -h, --help            显示此帮助消息并退出
  -c SESSION_COOKIE, --cookie SESSION_COOKIE
                        _session_id cookie 或 cookies.txt
  -q, --quiet           抑制输出
  -v, --version         显示程序的版本号并退出
  --db DB_PATH          用于跟踪帖子下载状态的数据库 (首次指定时创建表)
  --db-bypass-post-check
                        如果在数据库中标记为已完成，则绕过检查帖子是否有新内容
  --config CONFIG_FILE  配置文件路径 (默认: config.json)

下载选项:
  -i, --ignore-errors   在下载错误时继续
  -l #, --limit #       限制每个粉丝俱乐部处理的帖子数量 (不含 -n)
  -o OUTPUT_PATH, --output-directory OUTPUT_PATH
                        下载到的目录
  -s, --use-server-filenames
                        使用服务器定义的文件名下载
  -r, --mark-incomplete-posts
                        在不完整的帖子目录中添加 .incomplete 文件
  -m, --dump-metadata   将元数据存储到文件中 (包括粉丝俱乐部图标、封面和背景)
  -x, --parse-for-external-links
                        解析帖子中的外部链接
  -t, --download-thumbnail
                        下载帖子缩略图
  -f, --download-fanclubs
                        下载所有关注的粉丝俱乐部的帖子
  -p, --download-paid-fanclubs
                        下载所有付费计划粉丝俱乐部的帖子
  -n #, --download-new-posts #
                        从您的粉丝俱乐部时间线下载指定数量的新帖子
  -d %Y-%m, --download-month %Y-%m
                        仅下载特定发布时间月份的帖子，例如 2007-08 (不含 -n)
  --exclude EXCLUDE_FILE
                        包含要排除下载的文件名列表的文件
```

## 新增功能：配置文件与延迟调速 (config.json)
为了最小侵入地实现调速和参数保存，本版本支持直接从当前目录下的 `config.json` 加载参数。你不再需要编写长长的 bat 脚本，可以把所有配置写在里面。

**配置示例 (`config.json`)：**
```json
{
  "cookie": "你的 _session_id",
  "output_path": ".\\Download",
  "use_server_filenames": true,
  "dump_metadata": true,
  "ignore_errors": true,
  "request_min_delay": 1,
  "request_max_delay": 3,
  "post_min_delay": 5,
  "post_max_delay": 15,
  "file_min_delay": 2,
  "file_max_delay": 6,
  "max_retries": 15
}
```

**调速与网络参数说明：**
你可以针对每个环节设置 `min` (最小) 和 `max` (最大) 随机等待时间（单位为秒）：
- `request_min_delay` / `request_max_delay`: **每次发出 HTTP 网络请求之前**的随机等待时间。
- `post_min_delay` / `post_max_delay`: **每次完整处理完一个帖子之后**的随机等待时间。
- `file_min_delay` / `file_max_delay`: **每次成功下载完一个图片/视频/附件之后**的随机等待时间。
- `max_retries`: 当遇到网络报错、代理断开等请求失败问题时，最大自动重试次数。默认为 `15`。设置为 `0` 可无限重试。
- `retry_wait_time`: 每次网络请求失败后等待多少秒再重试。默认为 `3` 秒。
- `timeout`: 每次 HTTP 请求在无响应时强制判定为断开的最大等待秒数。默认为 `30` 秒（可解决卡死或僵尸连接的问题）。
- `proxy`: 代理设置。默认不填使用系统代理。填入 `"direct"` 则强制无视系统网络代理直连；也可填入 `"http://127.0.0.1:10809"` 等自定义代理。
- `month_limit`: 仅下载指定发布时间月份的帖子，例如 `["2021-12"]`。为了按真正发布时间过滤，脚本会在收集列表时读取单篇 post API 的 `posted_at`，而不是使用 fanclub 列表卡片上的更新时间。

如果某环节不需要等待，可以将其对应的配置从文件里去掉或设为 `0`。

> 注意：通过终端命令行传入的参数会覆盖 `config.json` 中的同名配置。

---

要跟踪帖子的下载，请使用 `--db` 指定数据库路径，例如 `--db ~/fantiadl.db`。遇到已经存在的帖子内容下载时，它们将被跳过。当父帖子下的所有内容都被下载后，该帖子将在数据库中被标记为已完成。如果未来的请求发现基于时间戳帖子被修改过，则会检查新内容；你可以通过设置 `--db-bypass-post-check` 禁用此行为。

使用 `-x` 解析外部链接时，会在你的根目录（由 `-o` 提供的目录或运行脚本的目录）中创建一个 .crawljob 文件，[JDownloader](http://jdownloader.org/)可以解析该文件。解析帖子时，链接将被追加并分配到其对应的帖子目录中以供下载。您可以手动将此文件导入 JDownloader (File -> Load Linkcontainer)，或设置 Folder Watch 插件来监视根目录中的 .crawljob 文件。

## 关于会话 Cookies
由于 Fantia 最近的改变，不再支持从命令行提供邮箱和密码登录。要登录，你必须使用 `-c/--cookie` 提供你的 Fantia 登录会话的 `_session_id` cookie。在你的浏览器中正常登录后，可以提取这个值并用于 FantiaDL。此值会过期，可能需要定期更新。

### Mozilla Firefox
1. 在 https://fantia.jp 上，按 Ctrl + Shift + I 打开开发者工具。
2. 选择顶部的 Storage (存储) 选项卡。在侧边栏的 Cookies 标题下选择 https://fantia.jp。
3. 找到 `_session_id` cookie 名称。点击该值以复制。

### Google Chrome
1. 在 https://fantia.jp 上，按 Ctrl + Shift + I 打开 DevTools。
2. 选择顶部的 Application (应用) 选项卡。在侧边栏的 Storage (存储) 标题下展开 Cookies 并选择 https://fantia.jp。
3. 找到 `_session_id` cookie 名称。点击该值以复制。

### 第三方扩展 (cookies.txt)
你也可以选择通过 `-c/--cookie` 传递传统 Netscape 格式的 cookies 文件路径，例如 `-c ~/cookies.txt`。使用类似 [cookies.txt](https://chrome.google.com/webstore/detail/cookiestxt/njabckikapfpffapmjgojcnbfjonfjfg) 的扩展程序，创建一个符合接受格式的文本文件：

```
# Netscape HTTP Cookie File
# https://curl.haxx.se/rfc/cookie_spec.html
# This is a generated file! Do not edit.

fantia.jp	FALSE	/	FALSE	1595755239	_session_id	a1b2c3d4...
```

只需要 `_session_id` cookie。

## 下载 (原版命令)
`pip install fantiadl`
https://pypi.org/project/fantiadl/

对于[新版本](https://github.com/bitbybyte/fantiadl/releases/latest)也提供了二进制文件。

## 构建需求
 - Python >=3.7
 - requests
 - beautifulsoup4

## 路线图
 - 更健全的日志记录
