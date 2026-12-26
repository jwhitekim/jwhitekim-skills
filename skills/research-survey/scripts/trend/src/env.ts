import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

/** 이 프로그램이 쓰는 키. secrets.env의 다른 키는 읽어 들이지 않는다. */
const KEYS = ["NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "DATA_GO_KR_KEY"];

/** 환경변수에 없는 키를 jw 스킬 공용 파일에서 읽는다(파일을 실행하지 않는다). */
export function loadSecrets(path = join(homedir(), ".config", "my-claude-skills", "secrets.env")): void {
  if (!existsSync(path)) return;
  const found: Record<string, string> = {};
  for (const line of readFileSync(path, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*(?:export\s+)?([A-Z0-9_]+)=(.*)$/);
    if (!m || !KEYS.includes(m[1])) continue;
    const v = m[2].trim();
    found[m[1]] = /^(["']).*\1$/.test(v) && v.length >= 2 ? v.slice(1, -1) : v;
  }
  for (const [k, v] of Object.entries(found)) if (!process.env[k] && v) process.env[k] = v;
}
