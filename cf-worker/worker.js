/**
 * Cloudflare Worker 反向代理与加速网关 for FantiaDL
 *
 * 功能：
 * 1. 代理 fantia.jp API 与网页，解决直连 DNS/SNI 污染与连接不稳定问题。
 * 2. 代理 cc.fantia.jp 与 c.fantia.jp CDN 媒体，保留 Range 请求头以支持断点续传。
 * 3. 完美转发 Cookie、User-Agent 等鉴权凭据，并补齐防盗链 Referer。
 * 4. 支持全局 URL 代理模式：GET /proxy?url=https://...
 */

export default {
  async fetch(request, env, ctx) {
    // 处理 CORS 预检请求（便于未来 WebUI 跨域调用）
    if (request.method === "OPTIONS") {
      return new Response(null, {
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Methods": "GET, HEAD, POST, PUT, DELETE, OPTIONS",
          "Access-Control-Allow-Headers": "*",
          "Access-Control-Max-Age": "86400",
        },
      });
    }

    const url = new URL(request.url);

    // 模式 A：直接通过参数代理任意 Fantia 相关资源 (/proxy?url=...)
    if (url.pathname === "/proxy") {
      const targetParam = url.searchParams.get("url");
      if (!targetParam) {
        return new Response("Missing 'url' query parameter", { status: 400 });
      }
      return proxyRequest(request, new URL(targetParam));
    }

    // 模式 B：路径映射网关
    //   /_cc/* -> https://cc.fantia.jp/*
    //   /_c/*  -> https://c.fantia.jp/*
    //   /*     -> https://fantia.jp/*
    let targetUrl;
    if (url.pathname.startsWith("/_cc/")) {
      targetUrl = new URL(url.pathname.replace(/^\/_cc/, "") + url.search, "https://cc.fantia.jp");
    } else if (url.pathname.startsWith("/_c/")) {
      targetUrl = new URL(url.pathname.replace(/^\/_c/, "") + url.search, "https://c.fantia.jp");
    } else {
      targetUrl = new URL(url.pathname + url.search, "https://fantia.jp");
    }

    return proxyRequest(request, targetUrl);
  },
};

async function proxyRequest(request, targetUrl) {
  // 只允许代理 Fantia 相关合法域名，防止成为公共开放代理
  const allowedHosts = ["fantia.jp", "www.fantia.jp", "cc.fantia.jp", "c.fantia.jp"];
  if (!allowedHosts.includes(targetUrl.hostname)) {
    return new Response(`Forbidden target host: ${targetUrl.hostname}`, { status: 403 });
  }

  // 构造发向上游的 Headers
  const newHeaders = new Headers(request.headers);

  // 修正 Host 与防盗链 Referer
  newHeaders.set("Host", targetUrl.hostname);
  newHeaders.set("Referer", "https://fantia.jp/");
  newHeaders.set("Origin", "https://fantia.jp");

  // 移除 Cloudflare 边缘特有头以避免冲突
  newHeaders.delete("cf-connecting-ip");
  newHeaders.delete("cf-ray");
  newHeaders.delete("cf-ipcountry");
  newHeaders.delete("cf-visitor");

  const upstreamRequest = new Request(targetUrl.toString(), {
    method: request.method,
    headers: newHeaders,
    body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
    redirect: "manual", // 手动处理重定向以确保跳转链可控
  });

  try {
    const response = await fetch(upstreamRequest);

    // 构造返回给客户端的 Headers
    const responseHeaders = new Headers(response.headers);
    responseHeaders.set("Access-Control-Allow-Origin", "*");
    responseHeaders.set("Access-Control-Expose-Headers", "Content-Range, Content-Length, Accept-Ranges, Content-Disposition");

    // 如果上游重定向至 cc.fantia.jp 等域名，做路径适配重写
    const location = response.headers.get("location");
    if (location && (response.status === 301 || response.status === 302 || response.status === 307 || response.status === 308)) {
      try {
        const locUrl = new URL(location, targetUrl);
        if (locUrl.hostname === "cc.fantia.jp") {
          responseHeaders.set("location", `/_cc${locUrl.pathname}${locUrl.search}`);
        } else if (locUrl.hostname === "c.fantia.jp") {
          responseHeaders.set("location", `/_c${locUrl.pathname}${locUrl.search}`);
        } else if (locUrl.hostname === "fantia.jp") {
          responseHeaders.set("location", `${locUrl.pathname}${locUrl.search}`);
        }
      } catch (e) {
        // 保留原 location
      }
    }

    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers: responseHeaders,
    });
  } catch (error) {
    return new Response(`Proxy Error: ${error.message}`, { status: 502 });
  }
}
