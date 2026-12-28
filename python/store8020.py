# Store8020 backend: runs inside the app through PyOtherSide.
# Reads the app list (apps.json in the Store8020 GitHub repo), looks up each
# app's latest GitHub release (or its newest build in Chum, with the libraries
# it needs), compares it with the version installed on the
# phone (rpm -q), downloads the RPM and installs it:
#   1. quietly with "pkcon install-local", when the phone allows that;
#   2. otherwise by handing the file to Sailfish's own installer (the QML side
#      opens it), then waiting until rpm shows the new version.
# Written for Python 3.5+ (no f-strings).

import gzip
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import pyotherside
except ImportError:  # allows testing outside the app
    class _Stub:
        @staticmethod
        def send(*args):
            print("send", *args)
    pyotherside = _Stub()

VERSION = "0.2.2"
PACKAGE = "harbour-store8020"
UA = "Store8020/%s (Sailfish OS; Commodore Callback 8020)" % VERSION
OWNER_REPO = "TECH4NEWBS-STORE/store8020"
CATALOG_URL = os.environ.get("STORE8020_CATALOG") or \
    "https://raw.githubusercontent.com/%s/main/apps.json" % OWNER_REPO
API = os.environ.get("STORE8020_API") or "https://api.github.com"
HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
DATA_DIR = os.environ.get("STORE8020_DATA") or os.path.join(HOME, ".local/share/org.store8020/harbour-store8020")
CACHE_DIR = os.environ.get("STORE8020_CACHE") or os.path.join(HOME, ".cache/org.store8020/harbour-store8020")
ARCH = os.environ.get("STORE8020_ARCH") or os.uname()[4]

DEFAULT_SETTINGS = {
    "method": "auto",       # auto | pkcon | installer   (auto: try pkcon, remember what worked)
    "works": "",            # the method that last installed something: pkcon | installer
    "lastCheck": 0,
    "autoCheck": True,      # check GitHub when the app opens (at most every 30 min)
}

_lock = threading.RLock()
_settings = dict(DEFAULT_SETTINGS)
_catalog = []        # list of app dicts from apps.json
_releases = {}       # app id -> install plan (see _plan)
_etags = {}          # url -> [etag, body]
_installed = {}      # package -> "version-release" or ""
_jobs = {}           # app id -> job dict while busy
_loaded = False


# ---------------------------------------------------------------- storage
def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with _lock:
        text = json.dumps(data, ensure_ascii=False)
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _save_settings():
    _write_json(os.path.join(DATA_DIR, "settings.json"), _settings)


def _save_cache():
    _write_json(os.path.join(CACHE_DIR, "state.json"),
                {"storeVersion": VERSION, "catalog": _catalog, "plans": _releases, "etags": _etags})


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    pyotherside.send("log", line)
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, "install.log")
        if os.path.exists(path) and os.path.getsize(path) > 200000:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def read_log():
    lines = []
    for p in (os.path.join(DATA_DIR, "install.log.old"), os.path.join(DATA_DIR, "install.log")):
        try:
            with open(p, "r", encoding="utf-8") as f:
                lines.extend(f.read().splitlines())
        except OSError:
            pass
    return lines[-300:]


def clear_log():
    for p in (os.path.join(DATA_DIR, "install.log.old"), os.path.join(DATA_DIR, "install.log")):
        try:
            os.remove(p)
        except OSError:
            pass
    return True


def _load():
    global _loaded, _catalog, _releases, _etags
    if _loaded:
        return
    s = _read_json(os.path.join(DATA_DIR, "settings.json"), {})
    for k in DEFAULT_SETTINGS:
        if k in s:
            _settings[k] = s[k]
    c = _read_json(os.path.join(CACHE_DIR, "state.json"), {})
    if c.get("storeVersion") != VERSION:
        # written by another version of the store (which may have read the app
        # list differently): start from the bundled list and check again at once
        c = {"etags": c.get("etags") or {}}
        _settings["lastCheck"] = 0
    _catalog = c.get("catalog") or _bundled_catalog()
    _releases = c.get("plans") or {}
    _etags = c.get("etags") or {}
    _loaded = True


def _bundled_catalog():
    for p in (os.path.join(HERE, "apps.json"), os.path.join(APP_DIR, "apps.json")):
        c = _read_json(p, None)
        if c and c.get("apps"):
            return c["apps"]
    return []


# ---------------------------------------------------------------- network
class RateLimited(Exception):
    pass


def _open(url, headers=None, timeout=25):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)


def _get(url, headers=None, timeout=25):
    h = {"Accept-Encoding": "gzip"}
    if headers:
        h.update(headers)
    with _open(url, h, timeout) as r:
        data = r.read()
        if r.headers.get("Content-Encoding", "").lower() == "gzip":
            data = gzip.decompress(data)
    return data


def _get_json_cached(url, headers=None):
    """GET with If-None-Match: GitHub doesn't count 304 answers against the
    60-requests-an-hour limit for phones without a login."""
    h = dict(headers or {})
    old = _etags.get(url)
    if old and old[0]:
        h["If-None-Match"] = old[0]
    try:
        req_h = {"User-Agent": UA, "Accept-Encoding": "gzip"}
        req_h.update(h)
        with urllib.request.urlopen(urllib.request.Request(url, headers=req_h), timeout=25) as r:
            data = r.read()
            if r.headers.get("Content-Encoding", "").lower() == "gzip":
                data = gzip.decompress(data)
            body = json.loads(data.decode("utf-8"))
            etag = r.headers.get("ETag", "")
            _etags[url] = [etag, body]
            return body
    except urllib.error.HTTPError as e:
        if e.code == 304 and old:
            return old[1]
        if e.code in (403, 429) and e.headers.get("X-RateLimit-Remaining") == "0":
            reset = e.headers.get("X-RateLimit-Reset")
            mins = 0
            try:
                mins = max(1, int((int(reset) - time.time()) / 60) + 1)
            except (TypeError, ValueError):
                pass
            raise RateLimited(mins)
        raise


def _nice_error(e):
    if isinstance(e, RateLimited):
        m = e.args[0] if e.args else 0
        return "GitHub asks to wait a bit (try again in %d min)" % m if m else "GitHub asks to wait a bit"
    s = str(e)
    if isinstance(e, urllib.error.HTTPError):
        return "Server error %d" % e.code
    if "timed out" in s or "Name or service not known" in s or "Temporary failure" in s \
            or "Network is unreachable" in s or "No address" in s or "nodename" in s:
        return "No connection"
    return s or e.__class__.__name__


# ---------------------------------------------------------------- versions
def _vsplit(s):
    return re.findall(r"\d+|[A-Za-z]+", s or "")


def vercmp(a, b):
    """rpm-style compare of "1.2.10-1" strings: -1, 0, 1."""
    pa, pb = _vsplit(a), _vsplit(b)
    for x, y in zip(pa, pb):
        if x.isdigit() and y.isdigit():
            x, y = int(x), int(y)
        elif x.isdigit() != y.isdigit():
            return 1 if x.isdigit() else -1
        if x != y:
            return 1 if x > y else -1
    if len(pa) != len(pb):
        return 1 if len(pa) > len(pb) else -1
    return 0


def short_version(v):
    """'0.1.2-1' -> '0.1.2' (the release number only matters when it isn't 1)."""
    if v.endswith("-1"):
        return v[:-2]
    return v


def installed_versions(packages):
    """{package: 'version-release' or ''} from the phone's rpm database."""
    out = dict((p, "") for p in packages)
    if not packages:
        return out
    try:
        r = subprocess.run(["rpm", "-q", "--qf", "%{NAME} %{VERSION}-%{RELEASE}\n"] + list(packages),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] in out:
                out[parts[0]] = parts[1]
    except (OSError, subprocess.SubprocessError) as e:
        log("rpm -q failed: %s" % e)
        # no rpm tool: at least tell installed from not installed
        for p in packages:
            if os.path.exists("/usr/share/applications/%s.desktop" % p):
                out[p] = "?"
    return out


# ---------------------------------------------------------------- catalog
# Every app gets a "plan": the packages that make it up, newest first known
# version of each, where to download them. A GitHub app is one package from
# its latest release; a Chum app is the app plus the libraries it needs from
# the same repository (only the ones the phone doesn't already have).

def _valid(a):
    return a.get("id") and a.get("package") and (a.get("repo") or a.get("source") in ("chum", "rpmmd"))


def _pick_asset(app, assets):
    pkg = app["package"]
    best = None
    for a in assets:
        n = a.get("name", "")
        if not n.startswith(pkg + "-") or not n.endswith(".rpm") or n.endswith(".src.rpm"):
            continue
        m = re.match(re.escape(pkg) + r"-(.+)\.([A-Za-z0-9_]+)\.rpm$", n)
        if not m:
            continue
        arch = m.group(2)
        if arch not in ("noarch", ARCH):
            continue
        cand = {"package": pkg, "file": n, "url": a.get("browser_download_url", ""), "size": a.get("size", 0),
                "version": m.group(1), "arch": arch, "sha256": ""}
        if best is None or vercmp(cand["version"], best["version"]) > 0:
            best = cand
    return best


def _github_plan(app):
    url = "%s/repos/%s/releases/latest" % (API, app["repo"])
    try:
        rel = _get_json_cached(url, {"Accept": "application/vnd.github+json"})
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"missing": True}
        raise
    asset = _pick_asset(app, rel.get("assets") or [])
    return {
        "source": "github",
        "tag": rel.get("tag_name", ""),
        "notes": (rel.get("body") or "").strip(),
        "published": rel.get("published_at", ""),
        "page": rel.get("html_url", ""),
        "parts": [asset] if asset else [],
        "missing": not asset,
    }


# ----- rpm-md repositories (Chum) -----
CHUM = os.environ.get("STORE8020_CHUM") or "https://repo.sailfishos.org/obs/sailfishos:/chum/{release}_{arch}/"
_repos = {}      # repo url -> {"primary": href, "pkgs": {name: pkg}, "prov": {capability: name}}
_phone_prov = {}  # capability -> True/False, from rpm -q --whatprovides (reset on every check)


def os_release():
    """'5.1' for Sailfish OS 5.1.0.x (Chum has one folder per major.minor)."""
    v = os.environ.get("STORE8020_OSVER", "")
    if not v:
        for path in ("/etc/sailfish-release", "/etc/os-release"):
            try:
                with open(path, "r") as f:
                    for line in f:
                        if line.startswith("VERSION_ID="):
                            v = line.split("=", 1)[1].strip().strip('"')
                            break
            except OSError:
                pass
            if v:
                break
    parts = v.split(".")
    return ".".join(parts[:2]) if len(parts) >= 2 else v


def _repo_urls(app):
    """Repository folders to try, newest first: this Sailfish OS version, then older
    ones. A new Sailfish release often comes before Chum opens a folder for it,
    and the previous release's builds normally run fine on it."""
    tpl = CHUM if app.get("source") == "chum" else app.get("url", "")
    rel = os_release()
    if not rel:
        raise IOError("Unknown Sailfish OS version")
    out = []
    try:
        major, minor = [int(x) for x in rel.split(".")[:2]]
        versions = ["%d.%d" % (major, m) for m in range(minor, -1, -1)]
    except ValueError:
        versions = [rel]
    if "{release}" not in tpl:
        versions = versions[:1]
    for v in versions[:4]:
        url = tpl.replace("{release}", v).replace("{arch}", ARCH)
        out.append((v, url if url.endswith("/") else url + "/"))
    return out


def _parse_primary(data):
    import xml.etree.ElementTree as ET
    C = "{http://linux.duke.edu/metadata/common}"
    R = "{http://linux.duke.edu/metadata/rpm}"
    pkgs = {}
    for _, el in ET.iterparse(__import__("io").BytesIO(data)):
        if el.tag != C + "package":
            continue
        arch = el.findtext(C + "arch")
        if arch in ("noarch", ARCH):
            v = el.find(C + "version")
            fmt = el.find(C + "format")
            prov = [e.get("name") for e in fmt.findall(R + "provides/" + R + "entry")]
            prov += [f.text for f in fmt.findall(C + "file") if f.text]
            req = [e.get("name") for e in fmt.findall(R + "requires/" + R + "entry")
                   if not e.get("name", "").startswith("rpmlib(")]
            ck = el.find(C + "checksum")
            t = el.find(C + "time")
            p = {"package": el.findtext(C + "name"), "version": "%s-%s" % (v.get("ver"), v.get("rel")),
                 "arch": arch, "href": el.find(C + "location").get("href"),
                 "size": int(el.find(C + "size").get("package") or 0),
                 "sha256": ck.text if ck is not None and ck.get("type") == "sha256" else "",
                 "summary": el.findtext(C + "summary") or "", "url": el.findtext(C + "url") or "",
                 "built": int(t.get("build") or 0) if t is not None else 0,
                 "provides": prov, "requires": req}
            old = pkgs.get(p["package"])
            if old is None or vercmp(p["version"], old["version"]) > 0:
                pkgs[p["package"]] = p
        el.clear()
    return pkgs


def _repo_index(url):
    """Package index of an rpm-md repository; downloaded again only when it changed."""
    md = _get(url + "repodata/repomd.xml").decode("utf-8", "replace")
    m = re.search(r'<data type="primary">.*?<location href="([^"]+)"', md, re.S)
    if not m:
        raise IOError("No package list in %s" % url)
    href = m.group(1)
    mem = _repos.get(url)
    if mem and mem["primary"] == href:
        return mem
    import hashlib
    cache = os.path.join(CACHE_DIR, "repo-" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:12] + ".json")
    disk = _read_json(cache, {})
    if disk.get("primary") == href and disk.get("pkgs"):
        pkgs = disk["pkgs"]
    else:
        log("downloading package list %s%s" % (url, href))
        data = _get(url + href, timeout=60)
        if href.endswith(".gz"):
            data = gzip.decompress(data)
        pkgs = _parse_primary(data)
        _write_json(cache, {"primary": href, "pkgs": pkgs})
    prov = {}
    for name, p in pkgs.items():
        for c in p["provides"]:
            prov.setdefault(c, name)
    _repos[url] = {"primary": href, "pkgs": pkgs, "prov": prov}
    return _repos[url]


def _phone_provides(cap):
    if cap not in _phone_prov:
        try:
            r = subprocess.run(["rpm", "-q", "--whatprovides", cap], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=20)
            _phone_prov[cap] = r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _phone_prov[cap] = False
    return _phone_prov[cap]


def _repo_plan(app):
    idx, url, built_for = None, "", ""
    for v, u in _repo_urls(app):
        try:
            idx = _repo_index(u)
            url, built_for = u, v
            break
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    if idx is None:
        return {"missing": True, "why": "No repository for Sailfish OS %s" % os_release()}
    pkgs, prov = idx["pkgs"], idx["prov"]
    main = pkgs.get(app["package"])
    if not main:
        return {"missing": True, "why": "Not in the repository for Sailfish OS %s" % os_release()}
    # the app and the repo libraries it needs, libraries first
    inst = {}
    order, seen = [], set()

    def visit(name):
        if name in seen:
            return
        seen.add(name)
        for req in pkgs[name]["requires"]:
            dep = prov.get(req)
            if not dep or dep == name or dep in seen:
                continue
            # a library the phone already has from Jolla's repos stays as it is;
            # one that came from this repo (installed or not) is part of the app
            if dep not in inst:
                inst.update(installed_versions([dep]))
            if not inst.get(dep) and _phone_provides(req):
                continue
            visit(dep)
        order.append(name)

    visit(app["package"])
    parts = []
    for n in order:
        p = pkgs[n]
        parts.append({"package": n, "file": os.path.basename(p["href"]), "url": url + p["href"],
                      "size": p["size"], "version": p["version"], "arch": p["arch"], "sha256": p["sha256"]})
    return {
        "source": app.get("source", "rpmmd"), "repoUrl": url,
        "builtFor": built_for if built_for != os_release() else "",
        "tag": main["version"], "notes": "",
        "published": time.strftime("%Y-%m-%d", time.gmtime(main["built"])) if main.get("built") else "",
        "page": app.get("homepage") or main.get("url", ""),
        "parts": parts, "missing": False,
    }


def _plan(app):
    if app.get("repo") and not app.get("source"):
        return _github_plan(app)
    return _repo_plan(app)


def _icon_file(app):
    return os.path.join(CACHE_DIR, "icons", re.sub(r"[^A-Za-z0-9_.-]", "_", app["id"]) + ".png")


def _fetch_icon(app):
    url = app.get("icon")
    if not url:
        return
    path = _icon_file(app)
    try:
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < 7 * 86400:
            return
        data = _get(url)
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    except Exception as e:  # icons are a nicety
        log("icon %s: %s" % (app["id"], _nice_error(e)))


def _icon_url(app):
    cands = [_icon_file(app), os.path.join(APP_DIR, "qml", "images", "apps", app["id"] + ".png"),
             "/usr/share/icons/hicolor/172x172/apps/%s.png" % app["package"],
             "/usr/share/icons/hicolor/128x128/apps/%s.png" % app["package"],
             "/usr/share/icons/hicolor/86x86/apps/%s.png" % app["package"]]
    for c in cands:
        if os.path.exists(c):
            return "file://" + c + "?" + str(int(os.path.getmtime(c)))
    return ""


def _all_packages():
    names = set(a["package"] for a in _catalog)
    for pl in _releases.values():
        for p in pl.get("parts") or []:
            names.add(p["package"])
    return sorted(names)


def _todo(plan):
    """Parts of a plan the phone still needs: missing or older than the repo's."""
    out = []
    for p in plan.get("parts") or []:
        have = _installed.get(p["package"], "")
        if not have or have == "?" or vercmp(p["version"], have) > 0:
            out.append(p)
    return out


def _display(v, repo):
    if not v or v == "?":
        return v
    return v.split("-")[0] if repo else short_version(v)


def _app_state(app):
    plan = _releases.get(app["id"]) or {}
    parts = plan.get("parts") or []
    main = parts[-1] if parts else None
    inst = _installed.get(app["package"], "")
    latest = main["version"] if main else ""
    todo = _todo(plan)
    if plan.get("missing"):
        status = "installed" if inst else "unavailable"
    elif not plan:
        status = "installed" if inst else "unknown"
    elif not inst:
        status = "get"
    elif todo:
        status = "update"
    else:
        status = "current"
    repo = plan.get("source") in ("chum", "rpmmd") or (app.get("source") in ("chum", "rpmmd"))
    shown_inst, shown_latest = _display(inst, repo), _display(latest, repo)
    if repo and status == "update" and shown_inst == shown_latest:
        shown_inst, shown_latest = inst, latest   # only the build number changed
    job = _jobs.get(app["id"])
    return {
        "id": app["id"], "name": app.get("name", app["id"]), "package": app["package"],
        "repo": app.get("repo", ""), "source": "chum" if app.get("source") == "chum" else ("repo" if repo else "github"),
        "summary": app.get("summary", ""), "description": app.get("description", ""),
        "self": bool(app.get("self")) or app["package"] == PACKAGE,
        "icon": _icon_url(app),
        "installed": shown_inst,
        "latest": shown_latest, "tag": plan.get("tag", ""), "notes": plan.get("notes", ""),
        "published": (plan.get("published") or "")[:10], "page": plan.get("page", "") or app.get("homepage", ""),
        "why": plan.get("why", ""), "builtFor": plan.get("builtFor", ""),
        "size": sum(p["size"] for p in (todo if inst else parts)),
        "parts": [{"package": p["package"], "version": _display(p["version"], repo),
                   "size": p["size"], "needed": p in todo} for p in parts],
        "status": status,
        "job": dict(job) if job else None,
    }


def state():
    with _lock:
        apps = [_app_state(a) for a in _catalog]
    return {"apps": apps, "settings": _settings, "version": VERSION, "arch": ARCH, "os": os_release(),
            "updates": len([a for a in apps if a["status"] == "update"])}


def init():
    _load()
    _installed.update(installed_versions(_all_packages()))
    return state()


def refresh_installed():
    _installed.update(installed_versions(_all_packages()))
    return state()


def check(force=False):
    """Fetch the app list and every app's latest version (GitHub releases, Chum)."""
    _load()
    errors = []
    _phone_prov.clear()
    try:
        if CATALOG_URL.startswith("/"):
            cat = _read_json(CATALOG_URL, {})
        else:
            cat = json.loads(_get(CATALOG_URL + "?t=%d" % int(time.time() // 300)).decode("utf-8"))
        apps = [a for a in (cat.get("apps") or []) if _valid(a)]
        if apps and int(cat.get("version", 1)) <= 1:
            with _lock:
                _catalog[:] = apps
    except Exception as e:
        log("app list: %s" % _nice_error(e))
        errors.append(e)
    limited = False
    for app in list(_catalog):
        if limited and app.get("repo") and not app.get("source"):
            continue
        try:
            plan = _plan(app)
            with _lock:
                _releases[app["id"]] = plan
        except Exception as e:
            log("check %s: %s" % (app["id"], _nice_error(e)))
            errors.append(e)
            if isinstance(e, RateLimited):
                limited = True
        _fetch_icon(app)
    _installed.update(installed_versions(_all_packages()))
    if len(errors) <= len(_catalog) // 2 or not errors:
        _settings["lastCheck"] = int(time.time())
        _save_settings()
    try:
        _save_cache()
    except OSError as e:
        log("cannot save cache: %s" % e)
    st = state()
    st["error"] = _nice_error(errors[0]) if errors else ""
    return st


# ---------------------------------------------------------------- install
def _app(app_id):
    for a in _catalog:
        if a["id"] == app_id:
            return a
    raise KeyError("Unknown app %s" % app_id)


def _job(app_id, **kw):
    with _lock:
        j = _jobs.setdefault(app_id, {"id": app_id})
        j.update(kw)
        snap = dict(j)
    pyotherside.send("job", snap)


def _end_job(app_id, ok, msg):
    with _lock:
        _jobs.pop(app_id, None)
    _installed.update(installed_versions(_all_packages()))
    pyotherside.send("jobDone", {"id": app_id, "ok": ok, "message": msg, "state": state()})


def _download(app_id, part, done_before, total):
    """Fetch one package into the cache; progress counts across all of the app's parts."""
    import hashlib
    d = os.path.join(CACHE_DIR, "packages")
    os.makedirs(d, exist_ok=True)
    for n in os.listdir(d):   # one file per package: drop older downloads
        if n.startswith(part["package"] + "-") and n != part["file"] and \
                re.match(re.escape(part["package"]) + r"-\d", n):
            try:
                os.remove(os.path.join(d, n))
            except OSError:
                pass
    path = os.path.join(d, part["file"])

    def digest(fn):
        h = hashlib.sha256()
        with open(fn, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    if os.path.exists(path) and part.get("size") and os.path.getsize(path) == part["size"] \
            and (not part.get("sha256") or digest(path) == part["sha256"]):
        return path
    part_path = path + ".part"
    with _open(part["url"], timeout=40) as r, open(part_path, "wb") as f:
        got, last = 0, 0
        while True:
            chunk = r.read(32768)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total and time.time() - last > 0.25:
                last = time.time()
                _job(app_id, stage="download", pct=min(100, int((done_before + got) * 100 / total)))
        f.flush()
        os.fsync(f.fileno())
    if part.get("size") and os.path.getsize(part_path) != part["size"]:
        raise IOError("Download incomplete (%d of %d bytes)" % (os.path.getsize(part_path), part["size"]))
    with open(part_path, "rb") as f:
        if f.read(4) != b"\xed\xab\xee\xdb":
            raise IOError("The download is not an RPM package")
    if part.get("sha256") and digest(part_path) != part["sha256"]:
        raise IOError("Checksum of %s does not match the repository" % part["file"])
    os.replace(part_path, path)
    return path


def _has_version(pkg, want):
    v = installed_versions([pkg]).get(pkg, "")
    return bool(v and v != "?" and vercmp(v, want) >= 0), v


def _all_in(parts):
    return all(_has_version(p["package"], p["version"])[0] for p in parts)


def _try_pkcon(app_id, paths, parts):
    exe = shutil.which("pkcon") or "/usr/bin/pkcon"
    cmd = [exe, "-y", "-p", "install-local"] + paths
    log("%s: %s" % (app_id, " ".join(cmd)))
    _job(app_id, stage="install", pct=-1)
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600,
                           stdin=subprocess.DEVNULL)
        out = r.stdout.decode("utf-8", "replace")
        code = r.returncode
    except subprocess.TimeoutExpired:
        out, code = "timed out after 10 minutes", -1
    except OSError as e:
        out, code = str(e), -1
    tail = [l for l in out.splitlines() if l.strip()][-8:]
    for l in tail:
        log("  pkcon: " + l)
    ok = _all_in(parts)
    log("%s: pkcon exit %s, %s" % (app_id, code, "all installed" if ok else "not installed"))
    return ok


def _wait_for_version(app_id, part, seconds):
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(1.5)
        if _has_version(part["package"], part["version"])[0]:
            return True
        with _lock:
            j = _jobs.get(app_id)
            if j is None or j.get("cancel"):
                return False
    return False


def _install_worker(app_id):
    app = _app(app_id)
    try:
        _installed.update(installed_versions(_all_packages()))
        plan = _releases.get(app_id) or {}
        if not plan.get("parts"):
            plan = _plan(app)
            with _lock:
                _releases[app_id] = plan
        parts = _todo(plan)
        if not parts:
            if not plan.get("parts"):
                raise IOError(plan.get("why") or "No package for this phone in the latest release")
            _end_job(app_id, True, "")
            return
        log("%s: installing %s" % (app_id, ", ".join("%s %s" % (p["package"], p["version"]) for p in parts)))
        total = sum(p.get("size") or 0 for p in parts)
        _job(app_id, stage="download", pct=0, steps=len(parts))
        paths, done = [], 0
        for p in parts:
            log("%s: download %s" % (app_id, p["url"]))
            paths.append(_download(app_id, p, done, total))
            done += p.get("size") or 0
        method = _settings.get("method", "auto")
        if method == "auto" and _settings.get("works") == "installer":
            method = "installer"
        if method in ("auto", "pkcon"):
            if _try_pkcon(app_id, paths, parts):
                _settings["works"] = "pkcon"
                _save_settings()
                log("%s: installed quietly" % app_id)
                for x in paths:
                    _cleanup(x)
                _end_job(app_id, True, "")
                return
            if method == "pkcon":
                raise IOError("The phone refused the quiet install (see Install log)")
        # hand the files to Sailfish's installer one at a time, libraries first:
        # the QML side opens each, the person taps Install, we wait for rpm
        n = len(parts)
        for i, (p, path) in enumerate(zip(parts, paths)):
            if _has_version(p["package"], p["version"])[0]:
                continue
            log("%s: handing %s to the Sailfish installer (%d of %d)" % (app_id, path, i + 1, n))
            _job(app_id, stage="confirm", pct=-1, file=path, step=i + 1, steps=n, part=p["package"])
            if not _wait_for_version(app_id, p, 600):
                with _lock:
                    cancelled = (_jobs.get(app_id) or {}).get("cancel")
                log("%s: %s" % (app_id, "cancelled" if cancelled else
                                "%s not installed after 10 minutes" % p["package"]))
                _end_job(app_id, False, "" if cancelled else "Not installed")
                return
            _cleanup(path)
        _settings["works"] = "installer"
        _save_settings()
        log("%s: installed through the Sailfish installer" % app_id)
        _end_job(app_id, True, "")
    except Exception as e:
        import traceback
        log("%s: failed: %s" % (app_id, traceback.format_exc().strip().splitlines()[-1]))
        _end_job(app_id, False, _nice_error(e))


def _cleanup(path):
    try:
        os.remove(path)
    except OSError:
        pass


def install(app_id):
    _load()
    _app(app_id)
    with _lock:
        if app_id in _jobs:
            return False
        _jobs[app_id] = {"id": app_id, "stage": "queued", "pct": -1}
    _queue.append(app_id)
    _kick()
    return True


# installs run one at a time (pkcon / the installer can't do two at once)
_queue = []
_worker = [None]


def _kick():
    with _lock:
        if _worker[0] is not None and _worker[0].is_alive():
            return
        t = threading.Thread(target=_run_queue, daemon=True)
        _worker[0] = t
        t.start()


def _run_queue():
    while True:
        with _lock:
            if not _queue:
                _worker[0] = None
                return
            app_id = _queue.pop(0)
        _install_worker(app_id)


def cancel(app_id):
    with _lock:
        if app_id in _queue:
            _queue.remove(app_id)
            _jobs.pop(app_id, None)
            pyotherside.send("jobDone", {"id": app_id, "ok": False, "message": "", "state": state()})
            return True
        j = _jobs.get(app_id)
        if j and j.get("stage") == "confirm":
            j["cancel"] = True
            return True
    return False


def update_all():
    st = state()
    ids = [a["id"] for a in st["apps"] if a["status"] == "update" and not a["self"]]
    # the store itself goes last, so the others are done before it restarts
    ids += [a["id"] for a in st["apps"] if a["status"] == "update" and a["self"]]
    for i in ids:
        install(i)
    return ids


# ---------------------------------------------------------------- open an app
def launch(app_id):
    app = _app(app_id)
    desktop = "/usr/share/applications/%s.desktop" % app["package"]
    exe = ""
    try:
        with open(desktop, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("Exec="):
                    exe = line[5:].strip()
                    break
    except OSError:
        raise IOError("Not installed")
    args = [a for a in exe.split() if not a.startswith("%")]
    if not args:
        raise IOError("No Exec line in %s" % desktop)
    if os.path.basename(args[0]) != "invoker":
        args = ["/usr/bin/invoker", "--type=silica-qt5", "--single-instance",
                "--desktop-file=%s.desktop" % app["package"], "-n"] + args
    log("open %s: %s" % (app_id, " ".join(args)))
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def restart_self():
    """Start a fresh App Store a moment after this one quits (after a self-update)."""
    cmd = "sleep 2; exec /usr/bin/invoker --type=silica-qt5 --single-instance " \
          "--desktop-file=%s.desktop -n /usr/bin/sailfish-qml %s" % (PACKAGE, PACKAGE)
    log("restart: " + cmd)
    subprocess.Popen(["/bin/sh", "-c", cmd], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return True


# ---------------------------------------------------------------- settings
def set_setting(name, value):
    if name in DEFAULT_SETTINGS:
        _settings[name] = value
        if name == "method":
            _settings["works"] = ""
        _save_settings()
    return _settings


# ---------------------------------------------------------------- dispatcher
_API = {
    "init": init, "check": check, "state": state, "refresh_installed": refresh_installed,
    "install": install, "cancel": cancel, "restart_self": restart_self, "update_all": update_all, "launch": launch,
    "set_setting": set_setting, "read_log": read_log, "clear_log": clear_log,
}


def api(name, args):
    try:
        return {"ok": True, "result": _API[name](*args)}
    except Exception as e:  # report to QML instead of raising
        import traceback
        pyotherside.send("log", traceback.format_exc())
        return {"ok": False, "error": _nice_error(e)}
