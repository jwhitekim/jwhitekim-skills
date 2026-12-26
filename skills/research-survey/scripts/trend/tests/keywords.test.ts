import test from "node:test";
import assert from "node:assert/strict";
import { count, stripParticle, terms, vocabulary } from "../src/keywords.ts";

test("조사는 뗀 말이 다른 제목에 단독으로 나올 때만 뗀다", () => {
  const known = vocabulary(["삼성 로봇", "에이전트 시대"]);
  assert.equal(stripParticle("삼성이", known), "삼성");
  assert.equal(stripParticle("에이전트가", known), "에이전트");
  assert.equal(stripParticle("하나금융티아이", known), "하나금융티아이");
  assert.equal(stripParticle("AI가", known), "AI");
  assert.equal(stripParticle("SKT는", known), "SKT");
});

test("흔한 말과 분야 검색어 낱말은 후보에서 빼고 두 단어 묶음을 만든다", () => {
  const t = terms("현대차그룹 아틀라스 공개…휴머노이드 양산", new Set(["휴머노이드"]));
  assert.ok(t.has("현대차그룹 아틀라스"));
  assert.ok(!t.has("공개") && !t.has("휴머노이드"));
});

test("후보별로 그 말이 나온 제목 수를 세고 묶음과 겹치는 단어는 뺀다", () => {
  const a = (title: string) => ({ date: "2026-12-25", title, link: `https://x.test/${title}` });
  const rows = count([a("현대차 아틀라스 양산"), a("현대차 아틀라스 시연"), a("로보택시 운행"), a("로보택시 확대")], new Set(), 2);
  assert.deepEqual(rows.map((r) => [r.term, r.titles]), [["로보택시", 2], ["현대차 아틀라스", 2]]);
  assert.equal(rows[0].per100, 50);
});
