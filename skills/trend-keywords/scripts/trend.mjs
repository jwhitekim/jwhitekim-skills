#!/usr/bin/env node
// 실행 진입점. TypeScript를 그대로 실행하므로 Node 버전을 먼저 검사한다.
if (Number(process.versions.node.split(".")[0]) >= 24) await import("./src/cli.ts");
else {
  console.error(`Node.js 24 이상이 필요합니다(현재 ${process.versions.node}).`);
  process.exitCode = 1;
}
