/** 기업명 매칭. 기업 사전은 분야 설정(fields/<분야>.json)의 companies에 둔다. */
import type { Row } from "./types.ts";
import { createHash } from "node:crypto";

import { field, onFieldChange, type Field } from "./field.ts";

// 영문 약칭(MS, SK, KT 등)이 다른 단어의 일부로 잡히지 않게 영문/숫자 경계를 둠
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** 현재 분야의 기업 사전(대표명 -> 별칭). 분야를 바꾸면 다시 만든다. */
export let COMPANIES: Record<string, string[]> = {};
// 동음이의어가 있는 짧은 이름은 기사에 제품·사업 문맥이 있을 때만 인정한다.
let CONTEXTS: Record<string, RegExp> = {};
export let COMPANY_DICTIONARY_VERSION = "";
let PATTERNS: { company: string; aliases: { alias: string; pattern: RegExp }[] }[] = [];

function build(f: Field): void {
  COMPANIES = f.companies;
  CONTEXTS = Object.fromEntries(Object.entries(f.contexts).map(([k, v]) => [k, new RegExp(v, "iu")]));
  COMPANY_DICTIONARY_VERSION = createHash("sha256").update(JSON.stringify({
    companies: COMPANIES, contexts: Object.entries(CONTEXTS).map(([k, v]) => [k, v.source, v.flags]), matcher: 2,
  })).digest("hex");
  PATTERNS = Object.entries(COMPANIES).map(([company, aliases]) => ({ company,
    aliases: aliases.map((alias) => ({ alias, pattern: new RegExp(
      `(?<![A-Za-z0-9])${esc(alias)}${f.particle_aliases.includes(alias)
        ? "(?=$|[^가-힣A-Za-z0-9]|(?:는|은|가|이|의|와|과|를|을|도|에서)(?=$|[^가-힣A-Za-z0-9]))"
        : "(?![A-Za-z0-9])"}`, "i") })),
  }));
}
build(field());
onFieldChange(build);

/** 원문을 복사하지 않고 매칭된 별칭과 위치만 제공한다. */
export function evidence(title: string, description = "") {
  const text = `${title} ${description}`;
  return PATTERNS.filter(({ company }) => !CONTEXTS[company] || CONTEXTS[company].test(text))
    .flatMap(({ company, aliases }) => aliases.flatMap(({ alias, pattern }) =>
    (["title", "description"] as const).filter((field) => pattern.test(field === "title" ? title : description))
      .map((field) => ({ company, alias, field }))));
}

/** text에 언급된 기업 대표명 목록. */
export function match(text: string): string[] {
  return [...new Set(evidence(text).map((e) => e.company))];
}

/** 제목에서 매칭됐는지. 수집 때 설명 문맥까지 보고 남긴 근거가 있으면 그것을 따른다. */
function titleMatched(a: Row, name: string): boolean {
  if (!a.match_evidence) return match(String(a.title)).includes(name);
  return (JSON.parse(String(a.match_evidence)) as ReturnType<typeof evidence>)
    .some((e) => e.company === name && e.field === "title");
}

/** 기사 목록(date, title, link, companies 포함, 최신순)을 기업별 언급 수 순위로 집계. */
export function rank(articles: Row[]): Row[] {
  const stats = new Map<string, Row>();
  for (const a of articles) {
    for (const name of new Set(String(a.companies ?? "").split(";").filter(Boolean))) {
      const inTitle = titleMatched(a, name);
      let s = stats.get(name);
      if (!s) {
        s = { company: name, articles: 0, title_articles: 0, description_only_articles: 0,
          latest: String(a.date), latest_title: String(a.title), latest_link: String(a.link),
          representative_title: String(a.title), representative_link: String(a.link) };
        stats.set(name, s);
      }
      if (inTitle && s.title_articles === 0) {
        s.representative_title = String(a.title);
        s.representative_link = String(a.link);
      }
      s.articles = Number(s.articles) + 1;
      const column = inTitle ? "title_articles" : "description_only_articles";
      s[column] = Number(s[column]) + 1;
    }
  }
  const ranked = [...stats.values()].sort((x, y) => Number(y.articles) - Number(x.articles));
  return ranked.map((s, i) => ({ rank: i + 1, ...s }));
}
