#!/usr/bin/env python3
"""개인 마이크로소프트 계정의 원드라이브에서 파일 목록을 보고, 내려받고, 올린다(Microsoft Graph API).

사용:
  onedrive.py login --start          기기 코드 로그인 시작. 접속 주소와 코드를 출력하고 바로 끝난다
  onedrive.py login --finish         사용자가 코드를 넣을 때까지 기다렸다가 토큰을 저장한다
  onedrive.py ls [원격경로]          폴더 목록(기본: 루트)
  onedrive.py get <원격경로> [로컬경로]
  onedrive.py put <로컬경로> [원격경로]   원격경로가 /로 끝나면 그 폴더 안에 같은 이름으로 올린다
  onedrive.py token                  웹 세션에 넣을 갱신 토큰을 출력한다(화면에만, 저장 안 함)

키(필수): ONEDRIVE_CLIENT_ID(Azure 앱 등록의 애플리케이션 ID).
토큰: ~/.config/my-claude-skills/onedrive-token.json에 저장한다. ONEDRIVE_REFRESH_TOKEN 환경변수가 새로 생기거나 바뀌면 저장된 토큰 대신 그 값을 쓴다.
표준 라이브러리만 쓴다. 출력은 JSON. 종료 코드: 0 성공, 1 키·토큰·API·파일 오류, 2 사용법 오류.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CONFIG = pathlib.Path("~/.config/my-claude-skills").expanduser()
SECRETS = CONFIG / "secrets.env"
TOKEN_FILE = CONFIG / "onedrive-token.json"
PENDING_FILE = CONFIG / "onedrive-login.json"
# 개인 계정 전용 앱이므로 consumers 테넌트를 쓴다.
AUTH = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPE = "Files.ReadWrite offline_access"
SIMPLE_LIMIT = 4 * 1024 * 1024
CHUNK = 320 * 1024 * 16  # 업로드 조각은 320KiB의 배수여야 한다(5MiB).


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


def client_id():
    cid = secret("ONEDRIVE_CLIENT_ID")
    if not cid:
        raise ApiError("ONEDRIVE_CLIENT_ID가 없다. Azure 앱 등록 후 환경변수나 secrets.env에 넣는다")
    return cid


def save_private(path, data):
    CONFIG.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        os.fchmod(fd, 0o600)  # 이미 있던 파일의 권한도 좁힌다.
        json.dump(data, f)


def request(method, url, data=None, headers=None, raw=False):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            err = json.loads(body)
        except ValueError:
            err = {"error": body.decode("utf-8", "replace")[:300]}
        raise ApiError("HTTP %s: %s" % (e.code, json.dumps(err, ensure_ascii=False)[:500])) from None
    except urllib.error.URLError as e:
        raise ApiError("접속 실패: %s (웹 세션이면 네트워크 허용 목록을 확인한다)" % e.reason) from None
    if raw:
        return body
    return json.loads(body) if body else {}


def form(url, fields):
    data = urllib.parse.urlencode(fields).encode()
    return request("POST", url, data, {"Content-Type": "application/x-www-form-urlencoded"})


# ---- 로그인과 토큰 ----

def login_start():
    r = form(AUTH + "/devicecode", {"client_id": client_id(), "scope": SCOPE})
    pending = {"device_code": r["device_code"], "interval": r.get("interval", 5),
               "expires_at": time.time() + r.get("expires_in", 900)}
    save_private(PENDING_FILE, pending)
    return {"verification_uri": r["verification_uri"], "user_code": r["user_code"],
            "expires_in": r.get("expires_in"), "next": "사용자가 코드를 넣은 뒤 login --finish 실행"}


def login_finish():
    try:
        pending = json.loads(PENDING_FILE.read_text())
    except (OSError, ValueError):
        raise ApiError("진행 중인 로그인이 없다. login --start부터 한다") from None
    interval = pending.get("interval", 5)
    while time.time() < pending["expires_at"]:
        try:
            tok = form(AUTH + "/token", {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": client_id(), "device_code": pending["device_code"]})
        except ApiError as e:
            msg = str(e)
            if "authorization_pending" in msg:
                time.sleep(interval)
                continue
            if "slow_down" in msg:
                interval += 5
                time.sleep(interval)
                continue
            raise
        store(tok)
        PENDING_FILE.unlink(missing_ok=True)
        return {"logged_in": True, "token_file": str(TOKEN_FILE)}
    PENDING_FILE.unlink(missing_ok=True)
    raise ApiError("코드 입력 시간이 지났다. login --start부터 다시 한다")


def env_mark():
    """환경변수 토큰이 바뀌었는지 비교할 해시. 없으면 None."""
    value = os.environ.get("ONEDRIVE_REFRESH_TOKEN")
    return hashlib.sha256(value.encode()).hexdigest() if value else None


def store(tok):
    save_private(TOKEN_FILE, {"env_mark": env_mark(), "refresh_token": tok["refresh_token"], "access_token": tok["access_token"],
                              "expires_at": time.time() + tok.get("expires_in", 3600) - 60})


def access_token():
    cached = {}
    try:
        cached = json.loads(TOKEN_FILE.read_text())
    except (OSError, ValueError):
        pass
    # 저장된 뒤 환경변수 토큰이 새로 생기거나 바뀌었으면 다른 계정일 수 있어 저장값을 버린다.
    if env_mark() and cached.get("env_mark") != env_mark():
        cached = {}
    if cached.get("access_token") and cached.get("expires_at", 0) > time.time():
        return cached["access_token"]
    refresh = cached.get("refresh_token") or os.environ.get("ONEDRIVE_REFRESH_TOKEN")
    if not refresh:
        raise ApiError("로그인 정보가 없다. login --start로 로그인하거나 ONEDRIVE_REFRESH_TOKEN을 넣는다")
    tok = form(AUTH + "/token", {"grant_type": "refresh_token", "client_id": client_id(),
                                 "refresh_token": refresh, "scope": SCOPE})
    store(tok)
    return tok["access_token"]


def export_token():
    access_token()  # 만료됐으면 갱신해서 최신 갱신 토큰을 저장한다.
    return {"ONEDRIVE_REFRESH_TOKEN": json.loads(TOKEN_FILE.read_text())["refresh_token"]}


# ---- 파일 작업 ----

def item_url(remote):
    path = remote.strip("/")
    if not path:
        return GRAPH + "/me/drive/root"
    return GRAPH + "/me/drive/root:/" + urllib.parse.quote(path) + ":"


def graph(method, url, data=None, headers=None):
    h = {"Authorization": "Bearer " + access_token()}
    h.update(headers or {})
    return request(method, url, data, h)


def summary(it):
    return {"name": it.get("name"), "type": "folder" if "folder" in it else "file",
            "size": it.get("size"), "modified": it.get("lastModifiedDateTime"),
            "web_url": it.get("webUrl")}


def ls(remote):
    url = item_url(remote) + "/children"
    items = []
    while url:
        r = graph("GET", url)
        items += [summary(it) for it in r.get("value", [])]
        url = r.get("@odata.nextLink")
    return {"path": "/" + remote.strip("/"), "items": items}


def get(remote, local):
    meta = graph("GET", item_url(remote))
    if "folder" in meta:
        raise ApiError("폴더는 받을 수 없다. ls로 파일을 고른다")
    dest = pathlib.Path(local or meta["name"])
    if dest.is_dir():
        dest = dest / meta["name"]
    # downloadUrl은 미리 인증된 주소라 Authorization 헤더 없이 받는다.
    dest.write_bytes(request("GET", meta["@microsoft.graph.downloadUrl"], raw=True))
    return {"saved": str(dest), "size": dest.stat().st_size}


def put(local, remote):
    src = pathlib.Path(local)
    if not src.is_file():
        raise ApiError("로컬 파일이 없다: %s" % local)
    if not remote or remote.endswith("/"):
        remote = (remote or "/") + src.name
    size = src.stat().st_size
    if size <= SIMPLE_LIMIT:
        it = graph("PUT", item_url(remote) + "/content", src.read_bytes(),
                   {"Content-Type": "application/octet-stream"})
        return summary(it)
    session = graph("POST", item_url(remote) + "/createUploadSession",
                    json.dumps({"item": {"@microsoft.graph.conflictBehavior": "replace"}}).encode(),
                    {"Content-Type": "application/json"})
    upload = session["uploadUrl"]
    it = {}
    with src.open("rb") as f:
        start = 0
        while start < size:
            chunk = f.read(CHUNK)
            end = start + len(chunk) - 1
            # 업로드 세션 주소에는 Authorization 헤더를 붙이지 않는다.
            it = request("PUT", upload, chunk, {"Content-Length": str(len(chunk)),
                                                "Content-Range": "bytes %d-%d/%d" % (start, end, size)})
            start = end + 1
    return summary(it)


def main():
    p = argparse.ArgumentParser(description="원드라이브 파일 주고받기")
    sub = p.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("login")
    g = lg.add_mutually_exclusive_group(required=True)
    g.add_argument("--start", action="store_true")
    g.add_argument("--finish", action="store_true")
    sub.add_parser("ls").add_argument("remote", nargs="?", default="/")
    gp = sub.add_parser("get")
    gp.add_argument("remote")
    gp.add_argument("local", nargs="?")
    pp = sub.add_parser("put")
    pp.add_argument("local")
    pp.add_argument("remote", nargs="?")
    sub.add_parser("token")
    a = p.parse_args()
    try:
        if a.cmd == "login":
            out = login_start() if a.start else login_finish()
        elif a.cmd == "ls":
            out = ls(a.remote)
        elif a.cmd == "get":
            out = get(a.remote, a.local)
        elif a.cmd == "put":
            out = put(a.local, a.remote)
        else:
            out = export_token()
    except ApiError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    except OSError as e:
        print(json.dumps({"error": "파일 또는 네트워크 오류: %s" % e}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
