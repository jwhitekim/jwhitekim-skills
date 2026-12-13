#!/usr/bin/env python3
"""카카오 로컬 API로 장소를 검색하고 주소와 좌표를 서로 바꾼다.

사용:
  kakao.py place "<키워드>" [--near "<지역>" | --x 경도 --y 위도] [--radius M] [--limit N] [--text]
  kakao.py geocode "<주소>" [--text]
  kakao.py reverse <경도> <위도> [--text]

키(필수): KAKAO_REST_API_KEY(Kakao Developers 앱의 REST API 키). 환경변수에 없으면 ~/.config/my-claude-skills/secrets.env에서 읽는다.
표준 라이브러리만 쓴다. 기본 출력은 JSON, --text는 사람이 읽는 목록.
"""
import argparse
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

SECRETS = pathlib.Path("~/.config/my-claude-skills/secrets.env").expanduser()
API = "https://dapi.kakao.com/v2/local/%s.json"


class ApiError(Exception):
    pass


def secret(name):
    """환경변수를 먼저 보고, 없으면 secrets.env의 NAME=값 줄을 읽는다(파일을 실행하지 않는다)."""
    value = os.environ.get(name)
    if value:
        return value
    try:
        lines = SECRETS.read_text().splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        m = re.match(r"\s*(?:export\s+)?%s=(.*)$" % re.escape(name), line)
        if m:
            v = m.group(1).strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            return v or None
    return None


def call(path, params, key):
    url = API % path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "KakaoAK " + key})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        try:
            err = json.loads(body)
            body = "%s %s" % (err.get("errorType") or err.get("code", ""), err.get("message", body))
        except (ValueError, AttributeError):
            pass
        raise ApiError("%s 요청 실패 (HTTP %d): %s" % (path, e.code, body.strip()))
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise ApiError("%s 요청 실패: %s" % (path, e))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def place(args, key):
    params = {"query": args.query, "size": max(1, min(args.limit, 15))}
    x, y = args.x, args.y
    if args.near:
        found = geocode_first(args.near, key)
        if not found:
            raise ApiError("'%s'의 기준 좌표를 찾지 못했습니다" % args.near)
        x, y = found["x"], found["y"]
    if x is not None and y is not None:
        params.update({"x": x, "y": y, "radius": max(0, min(args.radius, 20000)), "sort": "distance"})
    data = call("search/keyword", params, key)
    results = [{
        "id": d.get("id"),
        "name": d.get("place_name"),
        "category": d.get("category_name") or None,
        "address": d.get("road_address_name") or d.get("address_name") or None,
        "lot_address": d.get("address_name") or None,
        "phone": d.get("phone") or None,
        "x": num(d.get("x")),
        "y": num(d.get("y")),
        "distance_m": int(d["distance"]) if d.get("distance") else None,
        "url": d.get("place_url") or None,
    } for d in data.get("documents") or []]
    return {"mode": "place", "query": args.query, "center": {"x": x, "y": y} if x is not None else None,
            "total": (data.get("meta") or {}).get("total_count"), "results": results}


def geocode_first(text, key):
    """주소로 먼저 찾고, 없으면 키워드(랜드마크·지명)로 찾는다."""
    docs = call("search/address", {"query": text, "size": 1}, key).get("documents") or []
    if not docs:
        docs = call("search/keyword", {"query": text, "size": 1}, key).get("documents") or []
    if not docs:
        return None
    d = docs[0]
    road = d.get("road_address") or {}
    return {"x": num(d.get("x")), "y": num(d.get("y")),
            "address": road.get("address_name") or d.get("road_address_name") or d.get("address_name"),
            "matched": d.get("place_name") or d.get("address_name")}


def geocode(args, key):
    data = call("search/address", {"query": args.query, "size": 10}, key)
    results = []
    for d in data.get("documents") or []:
        road = d.get("road_address") or {}
        results.append({
            "address": d.get("address_name"),
            "road_address": road.get("address_name") or None,
            "building": road.get("building_name") or None,
            "zip": road.get("zone_no") or None,
            "x": num(d.get("x")),
            "y": num(d.get("y")),
        })
    return {"mode": "geocode", "query": args.query, "results": results}


def reverse(args, key):
    data = call("geo/coord2address", {"x": args.x, "y": args.y}, key)
    results = []
    for d in data.get("documents") or []:
        road = d.get("road_address") or {}
        lot = d.get("address") or {}
        results.append({
            "road_address": road.get("address_name") or None,
            "address": lot.get("address_name") or None,
            "building": road.get("building_name") or None,
            "zip": road.get("zone_no") or None,
        })
    return {"mode": "reverse", "x": args.x, "y": args.y, "results": results}


def render_text(out):
    rows = out["results"]
    if not rows:
        return "결과 없음"
    lines = []
    for i, r in enumerate(rows, 1):
        if out["mode"] == "place":
            meta = ", ".join(x for x in [r["category"], r["phone"], "%dm" % r["distance_m"] if r["distance_m"] is not None else None] if x)
            parts = ["%d. %s" % (i, r["name"]), meta, r["address"], "(%s, %s) %s" % (r["x"], r["y"], r["url"] or "")]
        elif out["mode"] == "geocode":
            parts = ["%d. %s" % (i, r["road_address"] or r["address"]), r["address"] if r["road_address"] else None, "(%s, %s)" % (r["x"], r["y"])]
        else:
            parts = ["%d. %s" % (i, r["road_address"] or r["address"]), r["address"] if r["road_address"] else None, r["building"]]
        lines.append("\n   ".join(p for p in parts if p))
    return "\n".join(lines)


def main(argv):
    ap = argparse.ArgumentParser(description="카카오 로컬 API (장소 검색·주소↔좌표)")
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("place", help="키워드로 장소 검색")
    p.add_argument("query")
    p.add_argument("--near", help="이 지역·주소 근처에서 거리순 검색")
    p.add_argument("--x", type=float, help="중심 경도")
    p.add_argument("--y", type=float, help="중심 위도")
    p.add_argument("--radius", type=int, default=2000, help="반경 m(0~20000). 중심이 있을 때만")
    p.add_argument("--limit", type=int, default=10, help="건수(1~15)")
    g = sub.add_parser("geocode", help="주소 → 좌표")
    g.add_argument("query")
    r = sub.add_parser("reverse", help="좌표 → 주소")
    r.add_argument("x", type=float, help="경도")
    r.add_argument("y", type=float, help="위도")
    for s in (p, g, r):
        s.add_argument("--text", action="store_true", help="사람이 읽는 형식으로 출력")
    args = ap.parse_args(argv)
    if args.mode == "place" and (args.x is None) != (args.y is None):
        ap.error("--x와 --y는 함께 줘야 합니다")

    key = secret("KAKAO_REST_API_KEY")
    if not key:
        print("Error: KAKAO_REST_API_KEY가 필요합니다. ~/.config/my-claude-skills/secrets.env에 KEY=값을 추가하거나 /jw:setup을 실행하세요.", file=sys.stderr)
        return 1
    try:
        out = {"place": place, "geocode": geocode, "reverse": reverse}[args.mode](args, key)
    except ApiError as e:
        print("Error: %s" % e, file=sys.stderr)
        return 1
    print(render_text(out) if args.text else json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
