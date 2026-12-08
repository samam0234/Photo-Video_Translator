// electron-builder afterPack 훅: 웹 서버(Next.js standalone)를 resources/web 으로 직접 복사한다.
// extraResources 는 node_modules 폴더를 빼 버려 server.js 가 실행되지 않으므로 이 방식을 쓴다.
// NSIS 설치 파일은 이 단계 이후의 폴더로 만들어지므로 설치본에도 그대로 들어간다.
const fs = require("node:fs");
const path = require("node:path");

exports.default = async function afterPack(context) {
  const from = path.join(context.packager.projectDir, "stage", "web");
  const to = path.join(context.appOutDir, "resources", "web");
  fs.rmSync(to, { recursive: true, force: true });
  fs.cpSync(from, to, { recursive: true });
  if (!fs.existsSync(path.join(to, "node_modules", "next"))) throw new Error("web/node_modules/next 복사 실패");
  console.log(`  • afterPack: 웹 서버 복사 완료 → ${to}`);
};
