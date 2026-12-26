/** 키워드 후보: 검색어마다 최근 뉴스 제목을 받아 자주 나온 단어·두 단어 묶음을 센다.
 *  판단(어느 키워드를 쓸지, 같이 쓸 단어·뺄 단어)은 하지 않는다. 기사 설명·본문은 쓰지 않고 제목만 센다. */
import type { Row, Source } from "./types.ts";
import { source as news } from "./sources/naver_news.ts";

// 조사·어미: 긴 것부터 떼어 낸다. 떼고 남은 말이 두 글자 이상일 때만 뗀다.
const PARTICLES = ["으로부터", "에서는", "에게서", "이라는", "으로는", "에서도", "으로", "에서", "에게", "까지", "부터", "처럼", "보다",
  "이나", "라는", "과의", "와의", "에는", "로는", "에도", "만의", "의", "은", "는", "이", "가", "을", "를", "에", "와", "과", "도", "로", "만"];

// 어느 분야 기사 제목에나 흔한 말. 후보에서 뺀다.
const STOPWORDS = new Set([
  "기자", "뉴스", "단독", "속보", "종합", "포토", "영상", "인터뷰", "칼럼", "사설", "기고", "오늘", "내일", "올해", "내년", "지난해", "이번",
  "관련", "대한", "위한", "통해", "위해", "대해", "따른", "등", "및", "것", "수", "더", "새", "첫", "중", "후", "전", "개", "명", "억", "조", "만",
  "국내", "글로벌", "세계", "시장", "기업", "기술", "산업", "업계", "분야", "시대", "미래", "핵심", "본격", "강화", "확대", "추진", "나선다",
  "나서", "속도", "선보여", "선보인다", "공개", "발표", "개최", "출시", "도입", "협력", "체결", "참가", "참여", "성공", "기반", "활용", "적용",
  "지원", "제공", "구축", "개발", "the", "and", "for", "with", "of", "to", "in", "a", "an",
]);

const SPLIT = /[^0-9A-Za-z가-힣+#.]+/u;

/** 조사를 뗀 말이 다른 제목에 단독으로도 나오거나 영문·숫자일 때만 뗀다(하나금융티아이 -> 하나금융티아 같은 오류 방지). */
export function stripParticle(t: string, known?: Set<string>): string {
  if (!/[가-힣]$/.test(t)) return t;
  for (const p of PARTICLES) {
    const base = t.slice(0, -p.length);
    if (t.endsWith(p) && [...base].length >= 2 && (!known || known.has(base.toLowerCase()) || /^[0-9A-Za-z+#.]+$/.test(base))) return base;
  }
  return t;
}

const raw = (title: string) => title.split(SPLIT).map((t) => t.replace(/^[.]+|[.]+$/g, "")).filter(Boolean);

/** 여러 제목에 단독으로 나온 낱말(소문자). 조사 떼기의 근거로 쓴다. */
export const vocabulary = (titles: string[]) => new Set(titles.flatMap(raw).map((t) => t.toLowerCase()));

/** 제목 하나의 낱말 목록(조사 뗀 뒤). */
export function words(title: string, known?: Set<string>): string[] {
  return raw(title).map((t) => stripParticle(t, known)).filter((t) => [...t].length >= 2 && !/^[\d.,]+$/.test(t));
}

/** 제목 하나에서 나온 후보(중복 없이): 단어와 이웃한 두 단어 묶음. 흔한 말과 분야 검색어의 낱말은 뺀다. */
export function terms(title: string, skip: Set<string>, known?: Set<string>): Map<string, string> {
  const ws = words(title, known);
  const out = new Map<string, string>(); // 소문자 키 -> 표시형
  const ok = (w: string) => !STOPWORDS.has(w.toLowerCase()) && !skip.has(w.toLowerCase());
  ws.forEach((w, i) => {
    if (ok(w)) out.set(w.toLowerCase(), w);
    const n = ws[i + 1];
    if (n && ok(w) && ok(n)) out.set(`${w} ${n}`.toLowerCase(), `${w} ${n}`);
  });
  return out;
}

const pct = (n: number, total: number) => (total ? Math.round((n * 1000) / total) / 10 : 0);

/** 기사 목록(title, link)에서 후보별로 그 말이 나온 제목 수를 센다. */
export function count(articles: Row[], skip: Set<string>, min: number): Row[] {
  const known = vocabulary(articles.map((a) => String(a.title)));
  const stats = new Map<string, { n: number; example: string; link: string; forms: Map<string, number> }>();
  for (const a of articles) {
    for (const [key, shown] of terms(String(a.title), skip, known)) {
      let s = stats.get(key);
      if (!s) stats.set(key, s = { n: 0, example: String(a.title), link: String(a.link), forms: new Map() });
      s.n++;
      s.forms.set(shown, (s.forms.get(shown) ?? 0) + 1);
    }
  }
  // 두 단어 묶음과 건수가 같은 단어는 묶음의 일부일 뿐이므로 뺀다.
  const kept = [...stats.entries()].filter(([, s]) => s.n >= min);
  const shadowed = new Set<string>();
  for (const [key, s] of kept) if (key.includes(" ")) for (const part of key.split(" "))
    if (stats.get(part)?.n === s.n) shadowed.add(part);
  return kept.filter(([key]) => !shadowed.has(key))
    .map(([key, s]) => ({ term: [...s.forms.entries()].sort((x, y) => y[1] - x[1])[0][0], kind: key.includes(" ") ? "두 단어" : "단어",
      titles: s.n, per100: pct(s.n, articles.length), example: s.example, link: s.link }))
    .sort((x, y) => Number(y.titles) - Number(x.titles) || String(x.term).localeCompare(String(y.term)));
}

const skip = (queries: string[]) => new Set(queries.flatMap((q) => words(q)).map((w) => w.toLowerCase()));

export const source: Source = {
  name: "keywords",
  label: "키워드",
  description: "네이버 뉴스 최근 기사 제목에서 자주 나온 단어·두 단어 묶음을 센다 (NAVER 키 필요, --input이면 불필요)",
  options: [
    { name: "query", type: "string[]", help: "여러 번 지정 가능 (기본: 분야 설정의 news)" },
    { name: "max", type: "integer", default: 100, help: "검색어당 최근 기사 수, 1~1000 (기본 100)" },
    { name: "min", type: "integer", default: 3, help: "제목 수가 이보다 적은 후보는 뺀다 (기본 3)" },
    { name: "top", type: "integer", default: 40, help: "출력할 후보 수 (기본 40)" },
    { name: "input", type: "string", default: "", help: "저장된 뉴스 기사 목록 JSON(뉴스 --mode articles)을 API 호출 없이 사용" },
  ],
  async fetch(opts) {
    const max = Number(opts.max ?? 100), min = Number(opts.min ?? 3), top = Number(opts.top ?? 40);
    if (!Number.isInteger(min) || min < 1 || !Number.isInteger(top) || top < 1) throw new Error("min과 top은 1 이상 정수여야 합니다.");
    const n: Record<string, unknown> = { mode: "articles", max, days: 0, review: "" };
    if (opts.input) n.input = opts.input;
    else if ((opts.query as string[] | undefined)?.length) n.query = opts.query;
    const articles = await news.fetch(n);
    const queries = n.query as string[];
    for (const k of ["query", "max", "days", "date-policy"]) opts[k] = n[k];
    const dates = articles.map((a) => String(a.date)).sort();
    opts._collection = { ...(n._collection as object), articles: articles.length, oldest: dates[0] ?? "", newest: dates.at(-1) ?? "" };
    console.error(`[키워드] 기사 ${articles.length}건 (${dates[0] ?? "-"}~${dates.at(-1) ?? "-"})`);
    return count(articles, skip(queries), min).slice(0, top).map((r, i) => ({ rank: i + 1, ...r }));
  },
};
