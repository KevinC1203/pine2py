"""Harness helper: fetch the public source of an open-source TradingView library.

The pine2py core never downloads anything; this tool (validation harness only) looks
up `user/name` with TradingView's public script search, downloads the requested
version's source from the public script endpoint (the same one the harness uses for
strategy sources) and stores it as LIBDIR/<user>/<name>/<version>.pine, which the
default resolver finds through PINE2PY_LIBPATH.  Closed-source / invite-only
libraries have no public source and stay unresolved.

usage: python tools/fetch_libs.py user/name/version ..."""
import json, os, re, sys, urllib.parse, urllib.request

LIBDIR = os.environ.get(
    "PINE2PY_LIB_CACHE",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "libs"),
)
# libraries the public search cannot find by name (id taken from the library's public page)
KNOWN_IDS = {("TradingView", "ta"): "PUB;77c0f0012daa4ff09d68b6f3bed95a7f"}
H = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity"}


def _get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30).read().decode("utf-8", "ignore")


SHIMDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libshims")


def fetch(user, name, version):
    shim = os.path.join(SHIMDIR, user, name, f"{version}.pine")
    if os.path.exists(shim):      # clean-room stand-ins for libraries with no public source
        return shim
    path = os.path.join(LIBDIR, user, name, f"{version}.pine")
    if os.path.exists(path):
        return path
    miss = path + ".missing"
    if os.path.exists(miss):
        return None
    norm = lambda x: "".join(ch for ch in (x or "").lower() if ch.isalnum())
    try:
        ids = [KNOWN_IDS[(user, name)]] if (user, name) in KNOWN_IDS else []
        if not ids:
            res = json.loads(_get("https://www.tradingview.com/pubscripts-suggest-json/?search=" + urllib.parse.quote(name)))
            res = res.get("results", []) if isinstance(res, dict) else res
            libs = [r for r in res if r.get("type") == 3 and norm(name) in
                    (norm(r.get("scriptName")), norm(r.get("title")), norm(r.get("shortTitle")))]
            # the author may have been renamed: prefer an author match, else any library of that name
            libs.sort(key=lambda r: (r.get("author") or {}).get("username", "").lower() != user.lower())
            ids = [r["scriptIdPart"] for r in libs]
        src = None
        for sid in ids:
            try:
                d = json.loads(_get(f"https://pine-facade.tradingview.com/pine-facade/get/{sid}/{version}"))
            except Exception:
                continue
            cand = d.get("source") or ""
            m = re.search(r"""library\(\s*(?:title\s*=\s*)?["']([^"']+)["']""", cand)
            if m and m.group(1) == name:          # the import path uses the library() title
                src = cand
                break
    except Exception as e:  # network / format problems: treat as unavailable
        print("fetch error", user, name, version, e, file=sys.stderr)
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not src:
        open(miss, "w").write("no public source found\n")
        return None
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    return path


def resolver(user, name, version):
    p = fetch(user, name, version)
    if p is None:
        return None
    with open(p, encoding="utf-8") as f:
        return f.read()


if __name__ == "__main__":
    for spec in sys.argv[1:]:
        u, n, v = spec.split("/")
        print(spec, fetch(u, n, int(v)))
