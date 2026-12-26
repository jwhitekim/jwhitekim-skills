/** 분야 설정: fields/<id>.json에 분야별 기본 검색어와 기업 사전을 둔다. 새 분야는 파일을 추가한다. */
import { readdirSync, readFileSync } from "node:fs";

export interface Field {
  id: string;
  name: string;
  /** 네이버 뉴스 기본 검색어 */
  news: string[];
  /** OpenAlex 논문 검색어 */
  papers: string;
  /** ITFIND 동향 기본 검색어 */
  reports: string[];
  /** 대표명 -> 기사에서 찾을 별칭 */
  companies: Record<string, string[]>;
  /** 동음이의어가 있는 기업: 이 정규식(플래그 iu)이 기사에 맞을 때만 인정 */
  contexts: Record<string, string>;
  /** 뒤에 조사가 붙은 한글 단어로만 인정할 짧은 별칭 */
  particle_aliases: string[];
}

export const DEFAULT_FIELD = "ai-agent";
const DIR = new URL("../fields/", import.meta.url);

const norm = (s: string) => s.replace(/\s+/g, "").toLowerCase();

/** 설치된 분야 id 목록. */
export function fieldIds(): string[] {
  return readdirSync(DIR).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5)).sort();
}

function check(id: string, f: any): Field {
  const bad = (what: string) => { throw new Error(`분야 설정 fields/${id}.json: ${what}`); };
  const strs = (v: unknown) => Array.isArray(v) && v.every((x) => typeof x === "string" && x.trim());
  if (!f || typeof f !== "object") bad("JSON 객체가 아닙니다.");
  if (typeof f.name !== "string" || !f.name.trim()) bad("name이 없습니다.");
  if (!strs(f.news) || !f.news.length) bad("news는 검색어 배열이어야 합니다.");
  if (typeof f.papers !== "string" || !f.papers.trim()) bad("papers는 검색어 문자열이어야 합니다.");
  if (!strs(f.reports) || !f.reports.length) bad("reports는 검색어 배열이어야 합니다.");
  if (!f.companies || typeof f.companies !== "object" || Object.values(f.companies).some((v) => !strs(v) || !(v as string[]).length))
    bad("companies는 {대표명: [별칭...]} 형식이어야 합니다.");
  const contexts = f.contexts ?? {};
  for (const [k, v] of Object.entries(contexts)) {
    if (!(k in f.companies)) bad(`contexts의 ${k}가 companies에 없습니다.`);
    try { new RegExp(String(v), "iu"); } catch { bad(`contexts의 ${k} 정규식이 잘못됐습니다.`); }
  }
  const particles = f.particle_aliases ?? [];
  if (!Array.isArray(particles) || (particles.length && !strs(particles))) bad("particle_aliases는 문자열 배열이어야 합니다.");
  return { id, name: f.name, news: f.news, papers: f.papers, reports: f.reports, companies: f.companies, contexts, particle_aliases: particles };
}

/** id(파일 이름)나 name(공백·대소문자 무시)으로 분야를 읽는다. */
export function loadField(key: string): Field {
  const ids = fieldIds();
  let id = ids.find((x) => x === key);
  if (!id) {
    for (const x of ids) {
      const f = JSON.parse(readFileSync(new URL(`${x}.json`, DIR), "utf8"));
      if (norm(String(f?.name ?? "")) === norm(key) || norm(x) === norm(key)) { id = x; break; }
    }
  }
  if (!id) throw new Error(`분야를 찾지 못했습니다: ${key} (있는 분야: ${ids.join(", ")})`);
  let raw;
  try { raw = JSON.parse(readFileSync(new URL(`${id}.json`, DIR), "utf8")); }
  catch (e) { throw new Error(`분야 설정 fields/${id}.json을 읽지 못했습니다: ${(e as Error).message}`); }
  return check(id, raw);
}

let current = loadField(DEFAULT_FIELD);
const listeners: ((f: Field) => void)[] = [];

export const field = (): Field => current;

/** 분야를 바꾸고 기업 사전 등 의존 모듈을 다시 만든다. */
export function useField(key: string): Field {
  current = loadField(key);
  for (const fn of listeners) fn(current);
  return current;
}

export function onFieldChange(fn: (f: Field) => void): void {
  listeners.push(fn);
}

/** 기본 분야는 예전 이름(뉴스, 논문, 동향)을 그대로 쓰고, 다른 분야는 '-<id>'를 붙인다. */
export const fieldLabel = (label: string): string => (current.id === DEFAULT_FIELD ? label : `${label}-${current.id}`);

/** 기본 분야가 아니면 실행 조건에 분야를 남긴다(예전 결과와의 비교 호환). */
export function tagField(opts: Record<string, unknown>): void {
  if (current.id !== DEFAULT_FIELD) opts.field = current.id;
}
