import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as companies from "../src/companies.ts";
import { DEFAULT_FIELD, field, fieldIds, fieldLabel, loadField, tagField, useField } from "../src/field.ts";
import { newsPeriod, NEWS_DATE_POLICY } from "../src/dates.ts";
import { source } from "../src/sources/naver_news.ts";
import { write } from "../src/output.ts";
import { writeMeta } from "../src/compare.ts";

// 분야 설정 파일로 옮기기 전 코드의 기업 사전 해시. 바뀌면 예전 결과와 비교·재집계가 깨진다.
const AI_AGENT_DICTIONARY = "612a9671b5fc91fd692ffb652b425efcc8698b645c9c552e6922220e26cb082c";

test("설치된 분야 파일은 모두 형식 검사를 통과한다", () => {
  assert.ok(fieldIds().includes(DEFAULT_FIELD));
  for (const id of fieldIds()) assert.equal(loadField(id).id, id);
});

test("분야는 파일 이름이나 이름(공백·대소문자 무시)으로 고른다", () => {
  assert.equal(loadField("피지컬AI").id, "physical-ai");
  assert.equal(loadField("ai 에이전트").id, "ai-agent");
  assert.throws(() => loadField("없는분야"), /분야를 찾지 못했습니다/);
});

test("기본 분야의 기업 사전은 예전 코드와 같은 해시를 낸다", (t) => {
  t.after(() => useField(DEFAULT_FIELD));
  useField(DEFAULT_FIELD);
  assert.equal(companies.COMPANY_DICTIONARY_VERSION, AI_AGENT_DICTIONARY);
  useField("physical-ai");
  assert.notEqual(companies.COMPANY_DICTIONARY_VERSION, AI_AGENT_DICTIONARY);
  useField(DEFAULT_FIELD);
  assert.equal(companies.COMPANY_DICTIONARY_VERSION, AI_AGENT_DICTIONARY);
});

test("분야를 바꾸면 기업 매칭, 저장 이름, 실행 조건이 함께 바뀐다", (t) => {
  t.after(() => useField(DEFAULT_FIELD));
  const title = "테슬라 옵티머스와 레인보우로보틱스, 휴머노이드 공개";
  assert.deepEqual(companies.match(title), []);
  assert.equal(fieldLabel("뉴스"), "뉴스");
  const o1: Record<string, unknown> = {};
  tagField(o1);
  assert.equal(o1.field, undefined);

  useField("physical-ai");
  assert.deepEqual(companies.match(title).sort(), ["Tesla", "레인보우로보틱스"]);
  assert.equal(fieldLabel("뉴스"), "뉴스-physical-ai");
  const o2: Record<string, unknown> = {};
  tagField(o2);
  assert.equal(o2.field, "physical-ai");
  assert.deepEqual(field().news.slice(0, 1), ["피지컬 AI"]);
});

test("다른 분야로 수집한 원본은 그 분야로만 재집계한다", async (t) => {
  const dir = mkdtempSync(join(tmpdir(), "field-snapshot-"));
  t.after(() => { rmSync(dir, { recursive: true, force: true }); useField(DEFAULT_FIELD); });
  const raw = join(dir, "raw.json");
  const collection = newsPeriod(7, new Date("2026-12-20T12:00:00Z"));
  write([{ date: "2026-12-20", title: "테슬라 옵티머스 양산", link: "https://example.test/r", companies: "Tesla",
    period: collection.period, match_evidence: "[]" }], "json", raw);
  writeMeta(raw, "news", { mode: "articles", days: 7, field: "physical-ai", "date-policy": NEWS_DATE_POLICY, _collection: collection });
  t.mock.method(globalThis, "fetch", async () => { throw new Error("API 호출 금지"); });

  useField(DEFAULT_FIELD);
  await assert.rejects(source.fetch({ input: raw, mode: "articles" }), /--field physical-ai/);
  useField("physical-ai");
  const rows = await source.fetch({ input: raw, mode: "articles" });
  assert.equal(rows[0].companies, "Tesla");
});
