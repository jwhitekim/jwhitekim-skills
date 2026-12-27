import assert from "node:assert/strict";
import { test } from "node:test";
import { source } from "../src/sources/naver_news.ts";

const NAMES = ["NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "CLAUDE_CODE_REMOTE"];

/** 환경변수를 바꿔 한 번 수집하고, 보낸 헤더를 돌려준다. */
async function sentHeaders(env: Record<string, string>): Promise<any> {
  const saved = NAMES.map((n) => process.env[n]);
  const realFetch = globalThis.fetch;
  let headers: any = null;
  for (const n of NAMES) delete process.env[n];
  Object.assign(process.env, env);
  globalThis.fetch = (async (_url: any, init: any) => {
    headers = init.headers;
    return new Response(JSON.stringify({ items: [] }));
  }) as typeof fetch;
  try {
    await source.fetch({ query: ["시험"], max: 1, days: 1 }).catch((e) => { if (!headers) throw e; });
  } finally {
    globalThis.fetch = realFetch;
    NAMES.forEach((n, i) => { if (saved[i] === undefined) delete process.env[n]; else process.env[n] = saved[i]; });
  }
  return headers;
}

test("키가 없으면 로컬에서는 요청하지 않고 멈춘다", async () => {
  await assert.rejects(sentHeaders({}), /NAVER_CLIENT_ID/);
});

test("웹에서는 키가 없어도 인증 헤더 없이 요청한다", async () => {
  assert.deepEqual(await sentHeaders({ CLAUDE_CODE_REMOTE: "true" }), {});
});

test("웹에서 일부 키만 있으면 있는 것만 붙인다", async () => {
  assert.deepEqual(await sentHeaders({ CLAUDE_CODE_REMOTE: "true", NAVER_CLIENT_ID: "id" }), { "X-NCP-APIGW-API-KEY-ID": "id" });
});
