# Cloudflare Worker 反向代理与加速网关部署教程

本 Worker 专为解决在直连或弱网环境下访问 `fantia.jp` 及下载图片/视频（`cc.fantia.jp`）出现连接超时、DNS污染或速度受限问题而设计。

---

## 方案原理

1. **解决痛点**：Fantia 媒体资源托管在日区 AWS S3 与 Cloudflare CDN。直连经常遭遇丢包或 403 防盗链阻断。
2. **边缘加速**：利用 Cloudflare 遍布全球的 Edge 节点代理中转，上游到 Fantia 服务器链路极佳。
3. **断点续传支持**：支持透传 `Range` 头，确保 `fantiadl` 的 `.part` 文件续传机制正常工作。

---

## 部署步骤（两分钟极速上线）

### 方式一：Cloudflare 网页控制台（免安装任何工具）

1. 登录 [Cloudflare Dashboard](https://dash.cloudflare.com/)。
2. 在左侧菜单点击 **Workers & Pages** -> **Create application** -> **Create Worker**。
3. 给 Worker 命名（例如 `fantia-proxy`），点击 **Deploy**。
4. 进入该 Worker 的详情页，点击右上角的 **Edit code**。
5. 将本项目中的 [`worker.js`](worker.js) 内容完整复制并粘贴替换原有代码。
6. 点击右上角 **Save and deploy**。
7. （推荐）在 Worker 设置 -> **Triggers** -> **Custom Domains** 中绑定一个属于你自己的二级域名（例如 `fantia-proxy.yourdomain.com`），因为 `*.workers.dev` 域名在部分国内网络可能受限。

### 方式二：使用 Wrangler CLI 命令行部署

```bash
# 1. 安装 wrangler（如未安装）
npm install -g wrangler

# 2. 登录 Cloudflare 账号
wrangler login

# 3. 部署
cd cf-worker
wrangler deploy
```

---

## 与 Fantiadl 配合使用

获取到你的 Worker 地址后（例如 `https://fantia-proxy.yourdomain.com`）：

### 1. 作为普通 HTTP 代理配合正向代理客户端（推荐）
如果你日常使用 Clash、v2rayA 或本地代理，可将 Worker 作为上游节点；或使用支持 HTTP 转发的工具。

### 2. 在 WebUI / 定制调用中使用
在开发或调用 API 时，将基础路径直接指向 Worker：
- 原 API：`https://fantia.jp/api/v1/posts/12345`
- 代理后：`https://fantia-proxy.yourdomain.com/api/v1/posts/12345`
- 原图片：`https://cc.fantia.jp/upload/xxx.jpg`
- 代理后：`https://fantia-proxy.yourdomain.com/_cc/upload/xxx.jpg`
