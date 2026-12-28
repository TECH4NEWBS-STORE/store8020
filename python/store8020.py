# Store8020 backend: runs inside the app through PyOtherSide.
# Reads the app list (apps.json in the Store8020 GitHub repo), looks up each
# app's latest GitHub release, compares it with the version installed on the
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

VERSION = "0.1.1"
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
_releases = {}       # repo -> release info (or {"missing": True})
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
                {"catalog": _catalog, "releases": _releases, "etags": _etags})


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
    _catalog = c.get("catalog") or _bundled_catalog()
    _releases = c.get("releases") or {}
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
        cand = {"name": n, "url": a.get("browser_download_url", ""), "size": a.get("size", 0),
                "version": m.group(1), "arch": arch}
        if best is None or vercmp(cand["version"], best["version"]) > 0:
            best = cand
    return best


def _fetch_release(app):
    url = "%s/repos/%s/releases/latest" % (API, app["repo"])
    try:
        rel = _get_json_cached(url, {"Accept": "application/vnd.github+json"})
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"missing": True}
        raise
    asset = _pick_asset(app, rel.get("assets") or [])
    return {
        "tag": rel.get("tag_name", ""),
        "notes": (rel.get("body") or "").strip(),
        "published": rel.get("published_at", ""),
        "page": rel.get("html_url", ""),
        "asset": asset,
    }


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
             "/usr/share/icons/hicolor/86x86/apps/%s.png" % app["package"]]
    for c in cands:
        if os.path.exists(c):
            return "file://" + c + "?" + str(int(os.path.getmtime(c)))
    return ""


def _app_state(app):
    rel = _releases.get(app["repo"]) or {}
    asset = rel.get("asset")
    inst = _installed.get(app["package"], "")
    latest = asset["version"] if asset else ""
    if rel.get("missing") or (rel and not asset):
        status = "installed" if inst else "unavailable"
    elif not rel:
        status = "installed" if inst else "unknown"
    elif not inst:
        status = "get"
    elif inst == "?" or vercmp(latest, inst) > 0:
        status = "update"
    else:
        status = "current"
    job = _jobs.get(app["id"])
    return {
        "id": app["id"], "name": app.get("name", app["id"]), "package": app["package"],
        "repo": app["repo"], "summary": app.get("summary", ""), "description": app.get("description", ""),
        "self": bool(app.get("self")) or app["package"] == PACKAGE,
        "icon": _icon_url(app),
        "installed": short_version(inst) if inst and inst != "?" else inst,
        "latest": short_version(latest), "tag": rel.get("tag", ""), "notes": rel.get("notes", ""),
        "published": (rel.get("published") or "")[:10], "page": rel.get("page", ""),
        "size": asset["size"] if asset else 0,
        "status": status,
        "job": dict(job) if job else None,
    }


def state():
    with _lock:
        apps = [_app_state(a) for a in _catalog]
    return {"apps": apps, "settings": _settings, "version": VERSION, "arch": ARCH,
            "updates": len([a for a in apps if a["status"] == "update"])}


def init():
    _load()
    _installed.update(installed_versions([a["package"] for a in _catalog]))
    return state()


def refresh_installed():
    _installed.update(installed_versions([a["package"] for a in _catalog]))
    return state()


def check(force=False):
    """Fetch the app list and every app's latest release from GitHub."""
    _load()
    errors = []
    try:
        if CATALOG_URL.startswith("/"):
            cat = _read_json(CATALOG_URL, {})
        else:
            cat = json.loads(_get(CATALOG_URL + "?t=%d" % int(time.time() // 300)).decode("utf-8"))
        apps = [a for a in (cat.get("apps") or []) if a.get("id") and a.get("package") and a.get("repo")]
        if apps and int(cat.get("version", 1)) <= 1:
            with _lock:
                _catalog[:] = apps
    except Exception as e:
        log("app list: %s" % _nice_error(e))
        errors.append(e)
    for app in list(_catalog):
        try:
            rel = _fetch_release(app)
            with _lock:
                _releases[app["repo"]] = rel
        except Exception as e:
            log("release %s: %s" % (app["repo"], _nice_error(e)))
            errors.append(e)
            if isinstance(e, RateLimited):
                break
        _fetch_icon(app)
    _installed.update(installed_versions([a["package"] for a in _catalog]))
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
    _installed.update(installed_versions([a["package"] for a in _catalog]))
    pyotherside.send("jobDone", {"id": app_id, "ok": ok, "message": msg, "state": state()})


def _download(app, asset):
    d = os.path.join(CACHE_DIR, "packages")
    os.makedirs(d, exist_ok=True)
    # one package file per app: drop older downloads
    for n in os.listdir(d):
        if n.startswith(app["package"] + "-") and n != asset["name"]:
            try:
                os.remove(os.path.join(d, n))
            except OSError:
                pass
    path = os.path.join(d, asset["name"])
    if os.path.exists(path) and asset.get("size") and os.path.getsize(path) == asset["size"]:
        return path
    _job(app["id"], stage="download", pct=0)
    part = path + ".part"
    with _open(asset["url"], timeout=40) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or asset.get("size") or 0)
        got, last = 0, 0
        while True:
            chunk = r.read(32768)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total and time.time() - last > 0.25:
                last = time.time()
                _job(app["id"], stage="download", pct=int(got * 100 / total))
        f.flush()
        os.fsync(f.fileno())
    if asset.get("size") and os.path.getsize(part) != asset["size"]:
        raise IOError("Download incomplete (%d of %d bytes)" % (os.path.getsize(part), asset["size"]))
    with open(part, "rb") as f:
        if f.read(4) != b"\xed\xab\xee\xdb":
            raise IOError("The download is not an RPM package")
    os.replace(part, path)
    return path


def _has_version(pkg, want):
    v = installed_versions([pkg]).get(pkg, "")
    return v and v != "?" and vercmp(v, want) >= 0, v


def _try_pkcon(app, path, want):
    exe = shutil.which("pkcon") or "/usr/bin/pkcon"
    cmd = [exe, "-y", "-p", "install-local", path]
    log("%s: %s" % (app["id"], " ".join(cmd)))
    _job(app["id"], stage="install", pct=-1)
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
                           stdin=subprocess.DEVNULL)
        out = r.stdout.decode("utf-8", "replace")
        code = r.returncode
    except subprocess.TimeoutExpired:
        out, code = "timed out after 5 minutes", -1
    except OSError as e:
        out, code = str(e), -1
    tail = [l for l in out.splitlines() if l.strip()][-8:]
    for l in tail:
        log("  pkcon: " + l)
    ok, v = _has_version(app["package"], want)
    log("%s: pkcon exit %s, installed now %s" % (app["id"], code, v or "nothing"))
    return ok


def _wait_for_version(app, want, seconds):
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(1.5)
        ok, v = _has_version(app["package"], want)
        if ok:
            return True
        with _lock:
            j = _jobs.get(app["id"])
            if j is None or j.get("cancel"):
                return False
    return False


def _install_worker(app_id):
    app = _app(app_id)
    try:
        rel = _releases.get(app["repo"]) or {}
        asset = rel.get("asset")
        if not asset:
            rel = _fetch_release(app)
            with _lock:
                _releases[app["repo"]] = rel
            asset = rel.get("asset")
        if not asset:
            raise IOError("No package for this phone in the latest release")
        want = asset["version"]
        log("%s: installing %s (%s)" % (app_id, asset["name"], asset["url"]))
        path = _download(app, asset)
        method = _settings.get("method", "auto")
        if method == "auto" and _settings.get("works") == "installer":
            method = "installer"
        if method in ("auto", "pkcon"):
            if _try_pkcon(app, path, want):
                _settings["works"] = "pkcon"
                _save_settings()
                log("%s: installed %s quietly" % (app_id, want))
                _cleanup(path)
                _end_job(app_id, True, "")
                return
            if method == "pkcon":
                raise IOError("The phone refused the quiet install (see Install log)")
        # hand the file to Sailfish's installer: the QML side opens it, the
        # person taps Install, and we wait for rpm to show the new version
        log("%s: handing %s to the Sailfish installer" % (app_id, path))
        _job(app_id, stage="confirm", pct=-1, file=path)
        if _wait_for_version(app, want, 600):
            _settings["works"] = "installer"
            _save_settings()
            log("%s: installed %s through the Sailfish installer" % (app_id, want))
            _cleanup(path)
            _end_job(app_id, True, "")
        else:
            with _lock:
                cancelled = (_jobs.get(app_id) or {}).get("cancel")
            log("%s: %s" % (app_id, "cancelled" if cancelled else "no new version after 10 minutes"))
            _end_job(app_id, False, "" if cancelled else "Not installed")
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
