# FantiaDL（中文修改版）

**返回英文版 README → [README.md](README.md)**

从 Fantia 粉丝俱乐部和帖子中下载媒体和其他数据。必须使用 `-c/--cookie` 参数直接提供会话 cookie，或者传递传统的 Netscape cookie 文件路径。请参阅[关于会话 Cookies](#关于会话-cookies) 部分。

本版本基于上游新增功能并做了深度集成，重点改动包括：
- 更精细的延迟/重试控制（含 429 节奏调整）；
- 优先使用 `config.json`、环境变量、CLI 参数的统一加载；
- 灵活的目录与下载行为开关，兼容 `-o/--output-directory` 原语义；
- 由 npm、pip 两种方式分发。

```
usage: fantiadl [options] url

positional arguments:
  url                   fanclub 或 post URL

options:
  -h, --help            显示帮助信息并退出
  -c SESSION_COOKIE, --cookie SESSION_COOKIE
                        _session_id cookie 或 cookies.txt 文件路径
  -q, --quiet           静默输出
  -v, --version         显示版本号并退出
  --db DB_PATH          用于记录下载进度的数据库（首次指定时创建）
  --db-bypass-post-check
                        跳过对已标记完成的帖子的更新检查
  -N, --non-interactive 无人值守模式；所有提示均返回默认值（适合 CI / 脚本）

download options:
  -i, --ignore-errors   下载出错时继续
  -l #, --limit #       每个 fanclub 最多处理多少帖子（与 -n 互斥）
  -o OUTPUT_PATH, --output-directory OUTPUT_PATH
                        下载目录（默认为当前目录）
  -s, --use-server-filenames
                        使用服务器端文件名
  -r, --mark-incomplete-posts
                        对内容不完整的帖子写 .incomplete 标记
  -m, --dump-metadata   保存 metadata.json（包含 fanclub 图标、封面、背景）
  -x, --parse-for-external-links
                        解析帖子正文中的外部链接
  -t, --download-thumbnail
                        下载帖子缩略图
  -f, --download-fanclubs
                        下载关注的所有 fanclub（受 -l 限制）
  -p, --download-paid-fanclubs
                        下载所有付费计划的 fanclub（受 -l 限制）
  -n #, --download-new-posts #
                        从时间线抓取最新 N 篇帖子
  -d %Y-%m, --download-month %Y-%m
                        仅下载指定月份发布的帖子（可多次；与 -n 互斥）
  --exclude EXCLUDE_FILE
                        提供不下载的文件名列表

rate limiting and tuning:
  --request-min-delay SECONDS   每次 HTTP 请求前的最小随机延迟
  --request-max-delay SECONDS   每次 HTTP 请求前的最大随机延迟
  --post-min-delay SECONDS      每个帖子处理完后最小随机延迟
  --post-max-delay SECONDS      每个帖子处理完后最大随机延迟
  --file-min-delay SECONDS      每个文件下载完后最小随机延迟
  --file-max-delay SECONDS      每个文件下载完后最大随机延迟
  --request-jitter SECONDS      每次请求额外追加的随机抖动 [0, N]
  --max-retries N               每次请求/下载的最大重试次数（0 表示不限次数）
  --retry-wait-time SECONDS     两次重试之间的等待时间
  --rate-limit-wait SECONDS     收到 429 时限流等待时长
  --interactive-429-threshold N 连续 N 次 429 后先询问你是否继续（0 禁用）
  --proxy PROXY                 代理（socks5://127.0.0.1:10808 / http://proxy:8080 / direct）
  --timeout SECONDS             HTTP 请求超时
  --user-agent UA               自定义 UA

behavior:
  --max-external-links N        单帖外部链接超过该值即不再写入 .crawljob
  --timeline-per-page N         时间线 API 每页数量（默认 24）
  --chunk-size BYTES            下载分片大小（默认 5 MiB）
  --keep-partial-files          下载失败时保留 .part 以便续传（默认）
  --no-keep-partial-files       下载失败时立即删除 .part
  --skip-paid-content           跳过付费栏内容并将帖子视为已完成（默认）
  --include-paid-content        尝试下载付费内容（覆盖配置中的 skip_paid_content）
```

## 安装方式

### npm（推荐）

```bash
npm install -g fantiadl
```

只试跑一次的临时调用：

```bash
npx fantiadl --version
```

npm 安装时会自动确认 Python 是否可用（支持 `python` 和 `python3`，必要时尝试 `python -m ensurepip`），并安装 `requirements.txt` 里的依赖。若中途失败，可以按屏幕提示手动执行相应平台的 Python 安装命令。

### pip / 源码方式

```bash
pip install -r requirements.txt
python -m fantiadl --help
```

如需进一步封装为桌面应用或 pipx/pipx 分发，可直接在仓库里继续扩展。

## 默认下载位置和规范组合

如果未提供 `-o/--output-directory`，脚本会把所有产物保存到当前工作目录 **`./`**。相应的高质量推荐配置已经放进 `config.json.example`，复制为 `config.json` 后再修改最适合自己的项即可。

`config.json` 支持新增字段的任何属性，常用示例：

```json
{
  "cookie": "你的 _session_id",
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

通过 CLI 显式传入的参数总会覆盖配置文件中的同名字段。

### 环境变量

| 变量 | 作用 |
| --- | --- |
| `FANTIADL_COOKIE` | `_session_id` cookie（或 cookies.txt 路径） |
| `FANTIADL_OUTPUT_DIR` | 默认输出目录 |
| `FANTIADL_PROXY` | 代理地址 |
| `FANTIADL_USER_AGENT` | 覆盖 UA |
| `FANTIADL_DB` | 数据库路径 |
| `FANTIADL_NON_INTERACTIVE` | `1` 关闭所有交互 |
| `FANTIADL_PYTHON` | 指定 npm 包装器中的 Python 解释器 |

## 关于会话 Cookies

由于 Fantia 最近的改动，命令行邮箱/密码登录方式已被禁用。你需要提供 `_session_id` cookie（浏览器登录 Fantia 后可在开发者工具中找到），它会随时间过期，需要定期更新。

### Mozilla Firefox
1. 打开 https://fantia.jp，按 Ctrl + Shift + I 进入开发者工具。
2. 选择 Storage（存储）面板 → Cookies → https://fantia.jp。
3. 找到 `_session_id`，复制其值。

### Google Chrome
1. 打开 https://fantia.jp，按 Ctrl + Shift + I 打开开发者工具。
2. 选择 Application 面板 → Storage → Cookies → https://fantia.jp。
3. 复制 `_session_id` 的值。

### 第三方扩展 (cookies.txt)
也可以通过 `-c/--cookie` 传递符合 Netscape 传统的 cookies 文件：

```
# Netscape HTTP Cookie File
# https://curl.haxx.se/rfc/cookie_spec.html
# This is a generated file! Do not edit.

fantia.jp	FALSE	/	FALSE	1595755239	_session_id	a1b2c3d4...
```

只需提供 `_session_id` 这一条即可。

## 构建要求

 - Python >= 3.8
 - requests[socks]
 - beautifulsoup4

## 路线图

 - 更健壮的日志记录
 - 元数据模板的完整可配置化
 - 完整的速率报表
 - macOS / Linux 单文件二进制

### 功能评估（结论）

整理这轮改造中考虑过、以及社区里反复出现的点，给出取舍判断：

- **429 限速阈值 + 询问机制** ✅ 已实现。`interactive_429_threshold`、`rate_limit_wait`、加上 `prompt.py` 全局开关，既对服务器友好也不会在睡觉时卡死。
- **npm 一键安装** ✅ 已实现。`npm install -g fantiadl` 会自动拉起 Python 环境；后续仍推荐补充 `pipx install fantiadl` 作为备选。
- **按模板组织目录**（例如 `{fanclub}/{post_id}/{title}`）— 待做。建议以 `--dir-template` 形式引入，而不是堆叠布尔开关。
- **Aria2 / 外部下载器整合** — 意义一般。脚本自身就够稳；若之后有需要，可加钩子而不是直接集成。
- **按内容类型过滤**（例如只要 `photo_gallery`）— 实现简单但需求小众，先用 `--exclude-file` 就足够。
- **Fantia OAuth 登录** — 官方不开放，暂不可行，继续用 cookie。
- **SQLite → JSON diff 同步** — 过度设计，现有数据库 + skip 语义已足够。

## 许可

MIT
