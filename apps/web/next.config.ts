import type { NextConfig } from "next";
import path from "node:path";

const nextConfig: NextConfig = {
  // 데스크톱 앱(Electron)에 넣을 독립 실행 서버(.next/standalone/server.js)를 만든다. 웹 배포에도 그대로 사용 가능.
  output: "standalone",
  // 루트 폴더(package.json 이 있음)를 작업 공간 루트로 잘못 추측하지 않도록 apps/web 으로 고정
  outputFileTracingRoot: path.join(__dirname),
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // 프록시가 요청 본문을 막을 때 기본 10MB라서, 2GB 영상 업로드보다 크게 둔다.
    proxyClientMaxBodySize: "3gb",
    serverActions: { bodySizeLimit: "3gb" },
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
