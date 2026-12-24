#!/usr/bin/env python3
"""PDF에서 글·그림을 뽑고, 페이지를 이미지로 만들고, 합치기·나누기·용량 줄이기를 한다.

사용:
  pdf.py setup [--check]                      PyMuPDF 준비(없으면 PyPI에서 휠을 받아 캐시에 푼다)
  pdf.py info   <PDF>                          페이지 수, 메타데이터, 페이지별 글자·그림·벡터 수
  pdf.py text   <PDF> [--pages P] [--out F]    글 뽑기. 페이지마다 '=== page N ===' 표시
  pdf.py find   <PDF> <정규식> [--pages P]     글에서 찾아 페이지, 줄 위치(x0,y0,x1,y1), 줄을 출력
  pdf.py images <PDF> --out DIR [--pages P] [--min-size PX]   들어 있는 그림 파일 꺼내기
  pdf.py render <PDF> --out DIR [--pages P] [--dpi N] [--clip x0,y0,x1,y1]   페이지를 PNG로
  pdf.py merge  <출력> <입력1> <입력2> ...      합치기
  pdf.py split  <PDF> --out <출력> --pages P    페이지 골라 새 PDF로
  pdf.py split  <PDF> --each DIR [--pages P]    한 페이지씩 나누기
  pdf.py compress <입력> <출력> [--dpi N] [--quality Q]   용량 줄이기

P는 1부터 세는 페이지 목록이다: '1-3,5,10-'(10쪽부터 끝까지).
입력 파일은 덮어쓰지 않는다. 출력 파일이 이미 있으면 --force가 있어야 덮어쓴다.
PyMuPDF 외에는 표준 라이브러리만 쓴다.
"""
import argparse
import hashlib
import json
import os
import pathlib
import platform
import re
import sys
import urllib.request
import zipfile

PYMUPDF_VERSION = "2.3"  # 시험한 버전. 바꾸면 다시 시험한다.
CACHE = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or "~/.cache").expanduser() / "my-claude-skills" / "pdf-tools"
LIB = CACHE / ("pymupdf-" + PYMUPDF_VERSION)


class Fail(Exception):
    pass


# ── PyMuPDF 준비 ────────────────────────────────────────────────────────────

def load_pymupdf():
    try:
        import pymupdf  # noqa: F401  (pip 등으로 이미 설치된 경우)
        return pymupdf
    except ImportError:
        pass
    if LIB.is_dir():
        sys.path.insert(0, str(LIB))
        try:
            import pymupdf
            return pymupdf
        except ImportError as e:
            raise Fail("캐시의 PyMuPDF를 불러오지 못했습니다(%s). 'pdf.py setup'을 다시 실행하세요." % e)
    raise Fail("PyMuPDF가 없습니다. 먼저 'pdf.py setup'을 실행하세요.")


def wheel_tag():
    m = platform.machine().lower()
    if sys.platform.startswith("linux"):
        return {"x86_64": "manylinux_2_28_x86_64", "amd64": "manylinux_2_28_x86_64",
                "aarch64": "manylinux_2_28_aarch64", "arm64": "manylinux_2_28_aarch64"}.get(m)
    if sys.platform == "darwin":
        return "macosx_11_0_arm64" if m == "arm64" else None
    if sys.platform == "win32":
        return {"amd64": "win_amd64", "x86_64": "win_amd64", "arm64": "win_arm64"}.get(m)
    return None


def setup(check):
    try:
        pm = load_pymupdf()
        print("준비됨: PyMuPDF %s (%s)" % (pm.__version__, pathlib.Path(pm.__file__).parent))
        return 0
    except Fail:
        if check:
            print("준비 안 됨: PyMuPDF가 없습니다.")
            return 1
    if sys.version_info < (3, 11):
        raise Fail("PyMuPDF %s 휠은 Python 3.11 이상이 필요합니다(지금 %s)." % (PYMUPDF_VERSION, platform.python_version()))
    tag = wheel_tag()
    if not tag:
        raise Fail("이 컴퓨터(%s %s)에 맞는 휠이 없습니다. 'python3 -m pip install pymupdf'로 설치하세요." % (sys.platform, platform.machine()))
    meta_url = "https://pypi.org/pypi/pymupdf/%s/json" % PYMUPDF_VERSION
    with urllib.request.urlopen(meta_url, timeout=30) as r:
        files = json.load(r)["urls"]
    pick = [f for f in files if f["filename"].endswith(tag + ".whl")]
    if not pick:
        raise Fail("PyPI에서 %s 휠을 찾지 못했습니다." % tag)
    f = pick[0]
    CACHE.mkdir(parents=True, exist_ok=True)
    whl = CACHE / f["filename"]
    print("내려받는 중: %s (%.0f MB)" % (f["filename"], f["size"] / 1e6), file=sys.stderr)
    urllib.request.urlretrieve(f["url"], whl)
    digest = hashlib.sha256(whl.read_bytes()).hexdigest()
    if digest != f["digests"]["sha256"]:
        whl.unlink()
        raise Fail("내려받은 파일의 해시가 PyPI 값과 다릅니다. 지웠습니다.")
    tmp = CACHE / ("tmp-" + PYMUPDF_VERSION)
    with zipfile.ZipFile(whl) as z:
        for name in z.namelist():
            p = pathlib.PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts:
                raise Fail("휠 안에 안전하지 않은 경로가 있습니다: %s" % name)
        z.extractall(tmp)
    whl.unlink()
    if LIB.exists():
        import shutil
        shutil.rmtree(LIB)
    tmp.rename(LIB)
    pm = load_pymupdf()
    print("준비됨: PyMuPDF %s (%s)" % (pm.__version__, LIB))
    return 0


# ── 공통 ────────────────────────────────────────────────────────────────────

def pages_of(spec, count):
    """'1-3,5,10-'을 0부터 세는 페이지 번호 목록으로 바꾼다."""
    if not spec:
        return list(range(count))
    out = []
    for part in spec.split(","):
        part = part.strip()
        m = re.fullmatch(r"(\d+)?(-)?(\d+)?", part)
        if not part or not m or (m.group(1) is None and m.group(3) is None):
            raise Fail("페이지 형식이 잘못됐습니다: %r (예: 1-3,5,10-)" % part)
        a = int(m.group(1)) if m.group(1) else 1
        b = (int(m.group(3)) if m.group(3) else count) if m.group(2) else a
        if a < 1 or b > count or a > b:
            raise Fail("페이지 범위 %r가 문서(%d쪽)를 벗어납니다." % (part, count))
        out.extend(range(a - 1, b))
    return out


def open_pdf(pm, path):
    p = pathlib.Path(path)
    if not p.is_file():
        raise Fail("파일이 없습니다: %s" % path)
    doc = pm.open(str(p))
    if doc.needs_pass:
        raise Fail("암호가 걸린 PDF입니다: %s" % path)
    return doc


def check_out(out, inputs, force):
    out = pathlib.Path(out).resolve()
    for i in inputs:
        if pathlib.Path(i).resolve() == out:
            raise Fail("입력 파일을 덮어쓸 수 없습니다: %s" % out)
    if out.exists() and not force:
        raise Fail("출력 파일이 이미 있습니다: %s (덮어쓰려면 --force)" % out)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def out_dir(d):
    d = pathlib.Path(d)
    d.mkdir(parents=True, exist_ok=True)
    return d


def size(p):
    return "%.1f KB" % (pathlib.Path(p).stat().st_size / 1024)


# ── 명령 ────────────────────────────────────────────────────────────────────

def cmd_info(pm, a):
    doc = open_pdf(pm, a.pdf)
    meta = {k: v for k, v in (doc.metadata or {}).items() if v}
    pages = []
    for i, page in enumerate(doc):
        chars = len(page.get_text().strip())
        imgs = len(page.get_images(full=True))
        pages.append({"page": i + 1, "size": [round(page.rect.width), round(page.rect.height)], "chars": chars, "images": imgs, "drawings": len(page.get_drawings()),
                      "likely_scanned": chars == 0 and imgs > 0})
    print(json.dumps({"file": a.pdf, "pages": doc.page_count, "metadata": meta, "per_page": pages},
                     ensure_ascii=False, indent=1))


def cmd_text(pm, a):
    doc = open_pdf(pm, a.pdf)
    parts = ["=== page %d ===\n%s" % (i + 1, doc[i].get_text(sort=True).rstrip()) for i in pages_of(a.pages, doc.page_count)]
    text = "\n\n".join(parts) + "\n"
    if a.out:
        out = check_out(a.out, [a.pdf], a.force)
        out.write_text(text, encoding="utf-8")
        print("저장: %s (%d자)" % (out, len(text)))
    else:
        sys.stdout.write(text)
    empty = [i + 1 for i in pages_of(a.pages, doc.page_count) if not doc[i].get_text().strip()]
    if empty:
        print("글자가 없는 페이지: %s (스캔본이면 OCR이 필요합니다)" % empty, file=sys.stderr)


def cmd_find(pm, a):
    doc = open_pdf(pm, a.pdf)
    rx = re.compile(a.pattern, re.I)
    hits = 0
    for i in pages_of(a.pages, doc.page_count):
        for block in doc[i].get_text("dict", sort=True)["blocks"]:
            for line in block.get("lines", []):
                text = "".join(sp["text"] for sp in line["spans"]).strip()
                if rx.search(text):
                    hits += 1
                    box = ",".join("%.0f" % v for v in line["bbox"])
                    print("p.%d [%s]: %s" % (i + 1, box, text))
    if not hits:
        print("찾지 못함: %s" % a.pattern, file=sys.stderr)
        return 1


def cmd_images(pm, a):
    doc = open_pdf(pm, a.pdf)
    d = out_dir(a.out)
    seen, n = set(), 0
    for i in pages_of(a.pages, doc.page_count):
        for k, img in enumerate(doc[i].get_images(full=True), 1):
            xref = img[0]
            if xref in seen:
                continue
            seen.add(xref)
            info = doc.extract_image(xref)
            if not info or min(info["width"], info["height"]) < a.min_size:
                continue
            f = d / ("p%03d-%d.%s" % (i + 1, k, info["ext"]))
            f.write_bytes(info["image"])
            n += 1
            print("%s %dx%d" % (f, info["width"], info["height"]))
    if not n:
        print("꺼낸 그림이 없습니다. 벡터로 그린 그림은 'render'로 페이지를 이미지로 만드세요.", file=sys.stderr)


def cmd_render(pm, a):
    doc = open_pdf(pm, a.pdf)
    d = out_dir(a.out)
    clip = None
    if a.clip:
        try:
            clip = pm.Rect(*[float(x) for x in a.clip.split(",")])
        except (TypeError, ValueError):
            raise Fail("--clip은 x0,y0,x1,y1 네 숫자입니다(단위 pt, 왼쪽 위가 0,0).")
    for i in pages_of(a.pages, doc.page_count):
        f = d / ("page-%03d.png" % (i + 1))
        doc[i].get_pixmap(dpi=a.dpi, clip=clip).save(str(f))
        print("%s (%s)" % (f, size(f)))


def cmd_merge(pm, a):
    out = check_out(a.output, a.inputs, a.force)
    res = pm.open()
    for p in a.inputs:
        res.insert_pdf(open_pdf(pm, p))
    res.save(str(out), garbage=3, deflate=True)
    print("저장: %s (%d쪽, %s)" % (out, res.page_count, size(out)))


def cmd_split(pm, a):
    doc = open_pdf(pm, a.pdf)
    sel = pages_of(a.pages, doc.page_count)
    if a.each:
        d = out_dir(a.each)
        stem = pathlib.Path(a.pdf).stem
        for i in sel:
            f = check_out(d / ("%s-p%03d.pdf" % (stem, i + 1)), [a.pdf], a.force)
            one = pm.open()
            one.insert_pdf(doc, from_page=i, to_page=i)
            one.save(str(f), garbage=3, deflate=True)
            print(f)
        return
    if not a.out or not a.pages:
        raise Fail("split은 --out과 --pages를 함께 주거나, --each DIR을 주세요.")
    out = check_out(a.out, [a.pdf], a.force)
    doc.select(sel)
    doc.save(str(out), garbage=3, deflate=True)
    print("저장: %s (%d쪽, %s)" % (out, len(sel), size(out)))


def cmd_compress(pm, a):
    out = check_out(a.output, [a.input], a.force)
    doc = open_pdf(pm, a.input)
    if a.dpi:
        doc.rewrite_images(dpi_threshold=a.dpi + 10, dpi_target=a.dpi, quality=a.quality)
    doc.save(str(out), garbage=4, deflate=True, clean=True)
    before, after = pathlib.Path(a.input).stat().st_size, out.stat().st_size
    print("저장: %s (%s → %s, %.0f%%)" % (out, size(a.input), size(out), after * 100 / before))
    if after >= before:
        print("줄지 않았습니다. --dpi 150처럼 그림 해상도를 낮춰 보세요.", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="PDF 글·그림 뽑기, 페이지 이미지, 합치기·나누기·압축")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("setup"); s.add_argument("--check", action="store_true")
    s = sub.add_parser("info"); s.add_argument("pdf")
    s = sub.add_parser("text"); s.add_argument("pdf"); s.add_argument("--pages"); s.add_argument("--out"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("find"); s.add_argument("pdf"); s.add_argument("pattern"); s.add_argument("--pages")
    s = sub.add_parser("images"); s.add_argument("pdf"); s.add_argument("--out", required=True); s.add_argument("--pages"); s.add_argument("--min-size", type=int, default=50)
    s = sub.add_parser("render"); s.add_argument("pdf"); s.add_argument("--out", required=True); s.add_argument("--pages"); s.add_argument("--dpi", type=int, default=150); s.add_argument("--clip")
    s = sub.add_parser("merge"); s.add_argument("output"); s.add_argument("inputs", nargs="+"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("split"); s.add_argument("pdf"); s.add_argument("--out"); s.add_argument("--each"); s.add_argument("--pages"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("compress"); s.add_argument("input"); s.add_argument("output"); s.add_argument("--dpi", type=int); s.add_argument("--quality", type=int, default=75); s.add_argument("--force", action="store_true")

    a = ap.parse_args()
    try:
        if a.cmd == "setup":
            return setup(a.check)
        if a.cmd == "merge" and len(a.inputs) < 2:
            raise Fail("합칠 입력 파일을 둘 이상 주세요.")
        pm = load_pymupdf()
        return globals()["cmd_" + a.cmd](pm, a) or 0
    except Fail as e:
        print("오류: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
