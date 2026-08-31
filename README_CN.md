# FantiaDL（中文版）

**[English README →](README.md)**

从 Fantia 粉丝俱乐部和帖子中下载媒体及其他数据。必须通过 `-c/--cookie` 参数直接提供会话 cookie，或通过传递传统的 Netscape cookie 文件路径。请参阅[关于会话 Cookies](#关于会话-cookies)部分。

## 安装方式

通过 npm 安装（推荐——会安装所需的一切，并把 `fantiadl` 加入 PATH）：

```bash
npm install -g fantiadl
```

不改全局安装，仅临时运行一次：

```bash
npx fantiadl --version
```

通过 pip / 源码方式安装：

```bash
pip install -r requirements.txt
python -m fantiadl --help
```

## 用法

```
usage: fantiadl [options] url

positional arguments:
  url                   fanclub or post URL

options:
  -h, --help            show this help message and exit
  -c SESSION_COOKIE, --cookie SESSION_COOKIE
                        _session_id cookie or cookies.txt
  -q, --quiet           suppress output
  -v, --version         show program's version number and exit
  --db DB_PATH          database to track post download state (creates tables when first specified)
  --db-bypass-post-check
                        bypass checking a post for new content if it's marked as completed on the database
  -N, --non-interactive never prompt for input; always use defaults (for unattended/CI runs)

download options:
  -i, --ignore-errors   continue on download errors
  -l #, --limit #       limit the number of posts to process per fanclub (excludes -n)
  -o OUTPUT_PATH, --output-directory OUTPUT_PATH
                        directory to download to (defaults to the current directory)
  --dir-template TEMPLATE
                        directory layout template per post, e.g. {fanclub}/{post_id}/{title} (default: {fanclub}/{post_id})
  -s, --use-server-filenames
                        download using server defined filenames
  -r, --mark-incomplete-posts
                        add .incomplete file to post directories that are incomplete
  -m, --dump-metadata   store metadata to file (including fanclub icon, header, and background)
  -x, --parse-for-external-links
                        parse posts for external links
  -t, --download-thumbnail
                        download post thumbnails
  -f, --download-fanclubs
                        download posts from all followed fanclubs
  -p, --download-paid-fanclubs
                        download posts from all fanclubs backed on a paid plan
  -n #, --download-new-posts #
                        download a specified number of new posts from your fanclub timeline
  -d %Y-%m, --download-month %Y-%m
                        download posts only from a specific posted_at month, e.g. 2007-08 (excludes -n)
  --exclude EXCLUDE_FILE
                        file containing a list of filenames to exclude from downloading

rate limiting and tuning:
  --request-min-delay SECONDS   minimum delay before each HTTP request
  --request-max-delay SECONDS   maximum delay before each HTTP request
  --post-min-delay SECONDS      minimum delay after each post is processed
  --post-max-delay SECONDS      maximum delay after each post is processed
  --file-min-delay SECONDS      minimum delay after each file download
  --file-max-delay SECONDS      maximum delay after each file download
  --request-jitter SECONDS      extra random jitter [0, N] added to every request
  --max-retries N               max retries per request/download (0 = unlimited)
  --retry-wait-time SECONDS     sleep between retry attempts
  --rate-limit-wait SECONDS     how long to sleep when Fantia returns HTTP 429
  --interactive-429-threshold N ask before sleeping after this many consecutive 429s (0 disables prompting)
  --proxy PROXY                 e.g. socks5://127.0.0.1:10808, http://proxy:8080 or "direct" to disable
  --timeout SECONDS             HTTP timeout
  --user-agent UA               custom User-Agent header

behavior:
  --max-external-links N        skip writing .crawljob if more than N external links are found in a single post
  --timeline-per-page N         page size for the timeline API (default 24)
  --chunk-size BYTES            download chunk size (default 5 MiB)
  --keep-partial-files          keep .part files on failed downloads so they can resume (default)
  --no-keep-partial-files       delete .part files on failure instead
  --skip-paid-content           mark posts with only paid content as complete (the default)
  --include-paid-content        attempt to download paid content (overrides skip_paid_content in config)
  --per-post-output {full,summary}
                                control per-post console output: 'full' prints all per-post messages, 'summary' collapses them to one line per post (default: full)
  --rate-report                 print a download summary report from the SQLite database (--db) instead of downloading
```

## 默认输出目录

如果省略 `-o/--output-directory`，所有下载产物都会保存到当前工作目录（`./`）。

如需全局修改默认目录，请设置 `FANTIADL_OUTPUT_DIR` 环境变量。

## 配置文件

默认情况下 FantiaDL 从当前工作目录读取 `config.json`。可通过 `--config` 指向其他位置。文件中的任何键都会直接映射到命令行参数（下划线代替连字符）。仓库根目录的 `config.json.example` 提供了一个可直接使用的起点——复制它并修改需要的值。

```json
{
  "cookie": "your _session_id",
  "output_path": ".",
  "use_server_filenames": true,
  "dump_metadata": true,
  "proxy": "socks5://127.0.0.1:10808",
  "skip_paid_content": true,
  "request_min_delay": 0,
  "request_max_delay": 0,
  "max_retries": 3,
  "non_interactive": false
}
```

### 环境变量

| 变量 | 作用 |
| --- | --- |
| `FANTIADL_COOKIE` | `_session_id` cookie（或 cookies.txt 文件路径） |
| `FANTIADL_OUTPUT_DIR` | 默认下载目录 |
| `FANTIADL_PROXY` | 代理 URL |
| `FANTIADL_USER_AGENT` | 覆盖 User-Agent 请求头 |
| `FANTIADL_DB` | 默认数据库路径 |
| `FANTIADL_NON_INTERACTIVE` | `1` 关闭所有交互提示 |
| `FANTIADL_PYTHON` | （仅 npm 包装器）指定要使用的 Python 解释器 |

## 关于会话 Cookies

由于 Fantia 最近的改动，命令行使用邮箱和密码登录已不再受支持。你需要通过 `-c/--cookie` 提供 Fantia 登录会话的 `_session_id` cookie。使用浏览器正常登录后，即可提取该值并与 FantiaDL 一起使用。该值会过期，可能需要定期更新。

### Mozilla Firefox
1. 在 https://fantia.jp 上，按 Ctrl + Shift + I 打开开发者工具。
2. 选择顶部的 Storage 标签页。在侧边栏中，选中 Cookies 下的 https://fantia.jp。
3. 找到 `_session_id` cookie 名称，点击其值进行复制。

### Google Chrome
1. 在 https://fantia.jp 上，按 Ctrl + Shift + I 打开开发者工具。
2. 选择顶部的 Application 标签页。在侧边栏中，展开 Storage 下的 Cookies 并选中 https://fantia.jp。
3. 找到 `_session_id` cookie 名称，点击其值进行复制。

### 第三方扩展（cookies.txt）
你也可以通过 `-c/--cookie` 传入传统的 Netscape cookie 文件，例如 `-c ~/cookies.txt`。使用 [cookies.txt](https://chrome.google.com/webstore/detail/cookiestxt/njabckikapfpffapmjgojcnbfjonfjfg) 之类的扩展，创建符合约定格式的文本文件：

```
# Netscape HTTP Cookie File
# https://curl.haxx.se/rfc/cookie_spec.html
# This is a generated file! Do not edit.

fantia.jp	FALSE	/	FALSE	1595755239	_session_id	a1b2c3d4...
```

只需要 `_session_id` 这一条 cookie。

## 构建要求

 - Python >= 3.8
 - requests[socks]
 - beautifulsoup4

## 路线图

 - 更健壮的日志记录
 - 下载文件附属的可选元数据
 - 限速仪表盘（`--rate-report`）
 - macOS / Linux 单文件二进制

## 许可

MIT
