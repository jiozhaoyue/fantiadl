# fantiadl-next（中文版）

**[English README →](README.md)**

从 Fantia 粉丝俱乐部和帖子中下载媒体及其他数据。必须通过 `-c/--cookie` 参数直接提供会话 cookie，或通过传递传统的 Netscape cookie 文件路径。请参阅[关于会话 Cookies](#关于会话-cookies)部分。

## 核心增强特性

- **微内核模块化架构与多线程并发下载（`-j/--concurrency`）**：拆分为 `transport`（HTTP 会话池、4xx 快速失败、429 退避、`.part` 断点续传）、`extractor`（页面/API 解析与声明式 `MediaTask` 任务规划）、`scheduler`（线程池并发调度，默认 4 并发）、`db`（线程安全 WAL 模式 SQLite 账本）与 `fs`（路径清洗与原子元数据落盘）。
- **高韧性防中断**：内置 HTTP `429` 退避等待、可配置重试与抖动、HTTP `Range` `.part` 断点续传，长时归档稳健跑完不轻易短路。
- **SQLite 全局下载账本**：跨目录自动记录已完成帖子与文件（支持 `--rate-report` 统计与 `--db-bypass-post-check` 跳过复查，可用 `--no-global-db` 关闭）。
- **按月精准筛选与干净落盘**：支持按发布月份筛选（`-d/--download-month YYYY-MM`）、自定义目录模板（`--dir-template {fanclub}/{post_id}`）；开启 `-m` 默认仅保存帖子元数据，作者头像/横幅/背景改为按需开启（`--download-fanclub-assets`）。
- **全局配置兜底与英文优先多语言 CLI**：当前目录无 `config.json` 时自动读取 `~/.config/fantiadl/config.json`（Windows 为 `%APPDATA%\fantiadl\config.json`）；CLI 默认英文输出（`--lang en`），支持 `--lang zh` 或 `FANTIADL_LANG=zh` 切换简体中文。

## 安装方式

### 方式 1：全平台一键安装脚本（推荐，自动注册全局 `fantiadl` 命令）

- **Windows (PowerShell)**:
  ```powershell
  irm https://raw.githubusercontent.com/jiozhaoyue/fantiadl-next/master/scripts/install.ps1 | iex
  # 或者在项目根目录下直接运行：
  .\scripts\install.ps1
  ```
- **Linux / macOS**:
  ```bash
  curl -fsSL https://raw.githubusercontent.com/jiozhaoyue/fantiadl-next/master/scripts/install.sh | bash
  # 或者在项目根目录下直接运行：
  chmod +x ./scripts/install.sh && ./scripts/install.sh
  ```

### 方式 2：下载独立免安装二进制（Windows `.exe` / Linux / macOS）

无需安装 Python 或 Node.js，直接前往 [GitHub Releases](https://github.com/jiozhaoyue/fantiadl-next/releases) 下载对应平台的单文件可执行文件（例如 `fantiadl-next-windows-x86_64.exe`），重命名为 `fantiadl.exe` 放入 PATH 目录即可使用。

### 方式 3：通过 npm 全局安装

- **从 GitHub 仓库全局安装（推荐，无需依赖 npm 注册表）**：
  ```bash
  npm install -g github:jiozhaoyue/fantiadl
  ```
- **从 npm 官方源安装**（若已发布至 npm）：
  ```bash
  npm install -g fantiadl-next
  ```
  npm 注册表的发布已自动化：推送 `v*` 标签会触发 `.github/workflows/release.yml` 中的 CI 任务自动执行 `npm publish`。该任务要求在仓库 Settings > Secrets and variables > Actions 中配置一次 `NPM_TOKEN` 仓库密钥（npm 的 automation 类型令牌）。
- **本地目录安装**：
  ```bash
  npm install -g .
  ```

### 方式 4：通过 pip / pipx 安装

- **通过 pipx 安装至独立全局环境（推荐 Python 用户）**：
  ```bash
  pipx install git+https://github.com/jiozhaoyue/fantiadl-next.git
  ```
- **通过 pip 从 GitHub 直接安装**：
  ```bash
  pip install git+https://github.com/jiozhaoyue/fantiadl-next.git
  ```
- **通过本地源码安装**：
  ```bash
  pip install -r requirements.txt
  pip install -e .
  fantiadl --help
  ```

## 用法

```
用法: fantiadl [选项] 链接

定位参数:
  url                   俱乐部(fanclub)或帖子(post)的链接

选项:
  -h, --help            显示此帮助信息并退出
  -c SESSION_COOKIE, --cookie SESSION_COOKIE
                        传入 _session_id cookie 或 cookies.txt 路径
  -q, --quiet           静默模式（不输出下载进度信息）
  -v, --version         显示程序的版本号并退出
  --db DB_PATH          用于记录帖子下载状态的 SQLite 数据库路径（首次指定时会自动建表）；除非指定 --no-global-db，下载记录同时会写入全局下载总账
  --db-bypass-post-check
                        如果帖子在数据库中已标记为“完成(completed)”，则跳过对该帖子新内容的检查
  --no-global-db        禁用机器级全局下载总账（默认：每次运行都会被记录）
  -N, --non-interactive 运行过程中不进行任何交互式提示；始终使用默认值（适用于无人值守或 CI 运行）

下载选项:
  -i, --ignore-errors   下载出错时继续执行，不中断任务
  -l 数量, --limit 数量
                        限制每个俱乐部下载帖子的最大数量（不适用于 -n 参数）
  -o 输出路径, --output-directory 输出路径
                        下载保存目录（默认保存至当前工作目录）
  --dir-template 模板
                        每个帖子的目录结构模板，例如：{fanclub}/{post_id}/{title}（默认值：{fanclub}/{post_id}）
  -s, --use-server-filenames
                        使用服务器定义的文件名进行下载
  -r, --mark-incomplete-posts
                        在下载未完成的帖子目录中添加 `.incomplete` 标记文件
  -m, --dump-metadata   保存元数据到文件（包含俱乐部的图标、头部和背景图等）
  -x, --parse-for-external-links
                        解析帖子中的外部链接
  -t, --download-thumbnail
                        下载帖子的缩略图
  -f, --download-fanclubs
                        下载你关注的所有俱乐部的帖子
  -p, --download-paid-fanclubs
                        下载你购买了付费方案的所有俱乐部的帖子
  -n 数量, --download-new-posts 数量
                        从你的俱乐部时间线(timeline)中下载指定数量的最新帖子
  -d 月份, --download-month 月份
                        仅下载特定发布月份的帖子，格式如 2007-08（不适用于 -n 参数）
  --exclude 排除文件
                        包含要排除下载的文件名列表的文件路径

速率限制与微调:
  --request-min-delay 秒数   每次 HTTP 请求前的最小延迟时间
  --request-max-delay 秒数   每次 HTTP 请求前的最大延迟时间
  --post-min-delay 秒数      处理完每个帖子后的最小延迟时间
  --post-max-delay 秒数      处理完每个帖子后的最大延迟时间
  --file-min-delay 秒数      下载完每个文件后的最小延迟时间
  --file-max-delay 秒数      下载完每个文件后的最大延迟时间
  --request-jitter 秒数      每次请求额外增加的随机抖动时间 [0, N]
  --max-retries 次数         每次请求/下载的最大重试次数（0 代表无限重试）
  --retry-wait-time 秒数     每次重试之间的等待时间
  --rate-limit-wait 秒数     当 Fantia 返回 HTTP 429 (被限流) 时需要等待的秒数
  --interactive-429-threshold 次数
                        连续遇到这么多次 429 报错后进行交互询问（设为 0 禁用询问并自动等待）
  --proxy 代理                 例如 socks5://127.0.0.1:10808，http://proxy:8080，或传入 "direct" 禁用代理
  --timeout 秒数             HTTP 请求超时时间
  --user-agent 浏览器标识     自定义 User-Agent 请求头

底层行为:
  --max-external-links 数量  如果单个帖子中包含的外部链接数量超过该值，则跳过生成 .crawljob 文件
  --timeline-per-page 数量   时间线 API 的单页数量（默认 24）
  --chunk-size 字节          下载分块大小（默认 5 MiB）
  --keep-partial-files          保留下载失败的临时分块 `.part` 文件以便续传（默认）
  --no-keep-partial-files       下载失败时删除临时分块 `.part` 文件，不予保留
  --skip-paid-content           将仅包含付费内容的帖子直接标记为已完成（默认）
  --include-paid-content        尝试下载付费内容（会覆盖配置文件中的 skip_paid_content 设置）
  --per-post-output {full,summary}
                        控制每个帖子的控制台输出：'full' 打印所有帖子的详细信息，'summary' 将每个帖子的信息压缩为一行输出（默认：full）
  --rate-report                 仅从 SQLite 数据库（--db，或全局下载总账）中打印并展示下载统计报告，而不进行实际下载
  --verify-level {off,quick,full}
                        下载后完整性校验级别：full=ffmpeg 全片解码（默认），quick=仅 ffprobe 读头部，off=关闭
  --no-verify                   禁用下载后完整性校验（不推荐）
```

## 完整性校验

每个文件下载完成后会自动做完整性校验，防止多进程争抢写坏 `.part` 导致文件损坏（表现为本地大小超过服务器真实大小、H.264 报 `Invalid NAL unit size`）。校验失败会删除坏文件并从零重下，不复用坏分片。

- **full（默认）**：视频用 `ffmpeg -v error -i <文件> -f null -` 全片解码；只要有任何错误输出即判损坏。图片用 PIL / ffmpeg 解码。
- **quick**：`ffprobe` 只读容器头部，速度快但查不出数据流损坏，仅作快速检查。
- 需要 `ffmpeg` / `ffprobe` 可用（推荐全局安装）；缺失时视频校验不可用。

独立校验已有文件（不下载，仅检查）：

```
python -m fantiadl.verify <目录|文件> [...]      # 全片解码校验
python -m fantiadl.verify --quick <目录|文件>    # 快速头部校验
```

输出示例：`[OK  ] video 645603386 B 时长=657.97s ...`；损坏时 `[FAIL] ... <- 原因`，且进程退出码为 1（可用于 CI 判定）。
```

## 默认输出目录

如果省略 `-o/--output-directory`，所有下载产物都会保存到当前工作目录（`./`）。

如需全局修改默认目录，请设置 `FANTIADL_OUTPUT_DIR` 环境变量。

## 下载总账

默认情况下，每次运行都会把下载记录写入一个机器级的 SQLite 总账（ledger），与 `--db` 相互独立。它只负责记录，不影响跳过/续传判断：指定 `--db` 时仍只读取该文件；不指定 `--db` 时下载行为与以前完全一致。

| 平台 | 总账默认路径 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\fantiadl\fantiadl.db` |
| macOS | `~/Library/Application Support/fantiadl/fantiadl.db` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/fantiadl/fantiadl.db` |

- 设置 `FANTIADL_GLOBAL_DB` 环境变量可覆盖总账路径。
- 传入 `--no-global-db` 可彻底禁用总账（不创建文件、不写入），适合便携或受限环境。
- 总账写入失败不会影响下载：首次失败会打印一次警告，之后本次运行不再尝试写入。
- `--rate-report` 无需 `--db` 即可使用：它会读取全局总账（指定 `--db` 时则读取该文件）。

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
| `FANTIADL_GLOBAL_DB` | 覆盖全局下载总账路径 |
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

## 致谢 / Credits

本项目基于以下优秀的开源项目二次开发与增强，特此致谢：
 - [bitbybyte/fantiadl](https://github.com/bitbybyte/fantiadl)（原项目核心架构与协议解析，作者：[bitbybyte](https://github.com/bitbybyte)）
 - [sawakage/fantiadl](https://github.com/sawakage/fantiadl)（贡献了重复 URL 去重等关键缺陷修复）

感谢原作者与所有社区贡献者的开源付出与奉献！

## 许可

MIT
