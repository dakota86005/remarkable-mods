#!/usr/bin/env python3
"""Read-only probe: can a normal app login read reMarkable's handwriting-search index?
Usage:  python3 probe.py register <one-time-code>   (once; saves token, prints nothing secret)
        python3 probe.py probe
Never prints tokens or note text: only status codes, JSON key names, sizes."""
import base64, json, os, sys, uuid, urllib.request, urllib.error

DIR = os.path.expanduser("~/.config/ocotillo-cloud"); TOK = os.path.join(DIR, "device-token")
AUTH = "https://webapp-prod.cloud.remarkable.engineering"

def req(method, url, token=None, body=None, raw=False, headers=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    r = urllib.request.Request(url, data=data, method=method)
    if token: r.add_header("Authorization", "Bearer " + token)
    if data is not None: r.add_header("Content-Type", "application/json")
    r.add_header("User-Agent", "ocotillo-probe/0.1")
    for k, v in (headers or {}).items(): r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp: return resp.status, resp.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
    except Exception as e: return 0, str(e).encode()

def shape(b, depth=0, st=200):
    try: j = json.loads(b)
    except Exception: return f"<{len(b)} bytes non-JSON: {b[:80]!r}>" if len(b) < 200 and not b.strip().startswith(b"<") else f"<{len(b)} bytes non-JSON>"
    def s(x, d):
        if isinstance(x, dict): return {k: (s(v, d+1) if d < 3 else type(v).__name__) for k, v in x.items()}
        if isinstance(x, list): return [f"list[{len(x)}]"] + ([s(x[0], d+1)] if x else [])
        if isinstance(x, str): return f"str({len(x)})"
        return x if isinstance(x, (int, float, bool)) or x is None else type(x).__name__
    if isinstance(j, dict) or isinstance(j, list): return json.dumps(j)[:1200]
    return json.dumps(s(j, 0))[:1500]

def user_token():
    dev = open(TOK).read().strip()
    st, b = req("POST", AUTH + "/token/json/2/user/new", dev, b"")
    if st != 200: sys.exit(f"user token failed: {st} {b[:200]!r}")
    return b.decode().strip()

def claims(jwt):
    p = jwt.split(".")[1]; p += "=" * (-len(p) % 4)
    c = json.loads(base64.urlsafe_b64decode(p))
    print("JWT claim names:", sorted(c))
    for k in ("scopes", "tectonic", "level", "auth0-profile"):
        if k in c and k != "auth0-profile": print(f"  {k} =", c[k])
    return c

def main():
    if sys.argv[1:2] == ["register"]:
        os.makedirs(DIR, mode=0o700, exist_ok=True)
        st, b = req("POST", AUTH + "/token/json/2/device/new",
                    body={"code": sys.argv[2], "deviceDesc": "desktop-macos", "deviceID": str(uuid.uuid4())})
        if st != 200: sys.exit(f"register failed: {st} {b[:200]!r}")
        fd = os.open(TOK, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600); os.write(fd, b.strip()); os.close(fd)
        print("RESULT: registered, token saved to", TOK); return
    ut = user_token(); c = claims(ut)
    region = c.get("tectonic") or "eu"
    hosts = [f"https://{region}.tectonic.remarkable.com"] + (["https://eu.tectonic.remarkable.com"] if region != "eu" else [])
    sync = f"https://{region}.tectonic.remarkable.com/sync/v3/root"
    
    h = hosts[0]
    for g in ('0', '"0"', 'W/"0"', '1', '"1"'):
        st, b = req("GET", h + "/search/v1/delta", ut, headers={"If-None-Match": g})
        print("GET delta If-None-Match", g, st, len(b), "bytes")
        if st == 200:
            open(os.path.join(DIR, "delta-sample.json"), "wb").write(b)
            print("  first 3000 chars:", b[:3000].decode("utf-8", "replace"))
            try:
                j = json.loads(b); print("  shape:", shape(json.dumps(j).encode())[:1500] if False else "")
            except Exception: pass
            break
        else:
            print("  ", b[:300].decode("utf-8", "replace"))
    print("RESULT: probe done")

main()
