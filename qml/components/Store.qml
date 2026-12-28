pragma Singleton
import QtQuick 2.0

// App state + bridge to python/store8020.py.
Item {
    id: store

    property bool ready: false
    property string problem: bridge.status === Loader.Error
        ? qsTr("App Store needs PyOtherSide (package pyotherside-qml-plugin-python3-qt5)")
        : ""
    property string version: ""
    property string arch: ""
    property string os: ""
    property var apps: []
    property int updates: 0
    property var settings: ({ method: "auto", works: "", lastCheck: 0, autoCheck: true })
    property bool checking: false
    property string error: ""
    property bool selfUpdated: false     // the App Store installed a new version of itself
    property double now: Date.now()
    readonly property bool busy: {
        for (var i = 0; i < apps.length; i++) if (apps[i].job) return true
        return false
    }

    signal message(string text)
    signal changed()

    Loader { id: bridge; source: "PyBridge.qml" }
    function _py() { return bridge.status === Loader.Ready ? bridge.item : null }

    Timer {
        interval: 30000; repeat: true; running: Qt.application.state === Qt.ApplicationActive
        onTriggered: store.now = Date.now()
    }
    Connections {
        target: Qt.application
        onStateChanged: if (Qt.application.state === Qt.ApplicationActive) store._onActive()
    }

    // Generic call: cb(result) on success, err(message) on failure.
    function call(name, args, cb, err) {
        var p = _py()
        if (!p || !ready) {
            var m = problem || qsTr("Still starting up, try again")
            if (err) err(m); else message(m)
            return
        }
        p.api(name, args, function (res) {
            if (res && res.ok) { if (cb) cb(res.result) }
            else { var e = res ? res.error : qsTr("Unknown error"); if (err) err(e); else message(e) }
        })
    }

    function _apply(st) {
        if (!st) return
        apps = st.apps
        updates = st.updates
        settings = st.settings
        if (st.version) version = st.version
        if (st.arch) arch = st.arch
        if (st.os) os = st.os
        changed()
    }

    function _ready() {
        ready = true
        call("init", [], function (st) {
            _apply(st)
            _maybeCheck()
        })
    }
    function _pyError(tb) { console.log("python error: " + tb) }

    function _onActive() {
        now = Date.now()
        if (!ready) return
        // the person may have removed an app meanwhile
        if (!busy) call("refresh_installed", [], _apply, function () {})
        _maybeCheck()
    }
    function _maybeCheck() {
        if (settings.autoCheck !== false && Date.now() / 1000 - (settings.lastCheck || 0) > 1800) check()
    }

    function check() {
        if (checking || !ready) return
        checking = true
        error = ""
        call("check", [true], function (st) {
            checking = false
            _apply(st)
            error = st.error || ""
            if (error) message(error)
        }, function (e) { checking = false; error = e; message(e) })
    }

    function appById(id) {
        for (var i = 0; i < apps.length; i++) if (apps[i].id === id) return apps[i]
        return null
    }
    function _setJob(id, job) {
        var a = apps.slice()
        for (var i = 0; i < a.length; i++) if (a[i].id === id) {
            var c = {}
            for (var k in a[i]) c[k] = a[i][k]
            c.job = job
            a[i] = c
        }
        apps = a
        changed()
    }

    // ----- installing -----
    function install(id) {
        var app = appById(id)
        if (!app || app.job) return
        _setJob(id, { id: id, stage: "queued", pct: -1 })
        call("install", [id], function () {}, function (e) { _setJob(id, null); message(e) })
    }
    function updateAll() {
        var n = 0
        for (var i = 0; i < apps.length; i++)
            if (apps[i].status === "update" && !apps[i].job) { _setJob(apps[i].id, { id: apps[i].id, stage: "queued", pct: -1 }); n++ }
        if (n === 0) { message(qsTr("Everything is up to date")); return }
        call("update_all", [], function () {}, function (e) { message(e) })
    }
    function cancel(id) { call("cancel", [id], function () {}, function () {}) }
    function openApp(id) {
        var app = appById(id)
        call("launch", [id], function () { message(qsTr("Opening %1…").arg(app ? app.name : "")) })
    }
    function restartSelf() {
        call("restart_self", [], function () { Qt.quit() }, function () { Qt.quit() })
    }

    property var _opened: ({})   // files already handed to the system installer
    function _onJob(j) {
        _setJob(j.id, j)
        if (j.stage === "confirm" && j.file && !_opened[j.file]) {
            var o = _opened; o[j.file] = true; _opened = o
            var app = appById(j.id)
            message(j.steps > 1 ? qsTr("Tap Install (%1 of %2)").arg(j.step).arg(j.steps)
                                : qsTr("Tap Install to finish installing %1").arg(app ? app.name : ""))
            Qt.openUrlExternally("file://" + j.file)
        }
    }
    function _onJobDone(r) {
        var app = appById(r.id)
        _apply(r.state)
        if (r.ok) {
            if (app && app.self) selfUpdated = true
            message(qsTr("%1 is installed").arg(app ? app.name : r.id))
        } else if (r.message) {
            message((app ? app.name + ": " : "") + r.message)
        }
        var o = _opened
        for (var f in o) if (f.indexOf(app ? app.package : "?") >= 0) delete o[f]
        _opened = o
    }

    // ----- settings -----
    function setSetting(name, value) {
        var s = {}
        for (var k in settings) s[k] = settings[k]
        s[name] = value
        if (name === "method") s.works = ""
        settings = s
        call("set_setting", [name, value], function () {}, function () {})
    }

    // ----- text helpers -----
    function ago(t) {
        if (!t) return qsTr("never")
        var m = Math.floor((now / 1000 - t) / 60)
        if (m < 1) return qsTr("just now")
        if (m < 60) return qsTr("%1 min ago").arg(m)
        var h = Math.floor(m / 60)
        if (h < 24) return qsTr("%1 h ago").arg(h)
        return qsTr("%1 days ago").arg(Math.floor(h / 24))
    }
    function sourceText(a) {
        if (!a) return ""
        if (a.source === "chum") return qsTr("From Chum, the Sailfish community repository")
            + (a.builtFor ? qsTr(" (built for Sailfish OS %1, Chum has no %2 folder yet)").arg(a.builtFor).arg(os) : "")
        if (a.source === "repo") return qsTr("From its own package repository")
        return qsTr("From GitHub releases")
    }
    function sizeText(b) {
        if (!b) return ""
        if (b < 1024 * 1024) return Math.max(1, Math.round(b / 1024)) + " kB"
        return (b / 1024 / 1024).toFixed(1) + " MB"
    }
    function jobText(j) {
        if (!j) return ""
        if (j.stage === "queued") return qsTr("Waiting…")
        if (j.stage === "download") return qsTr("Downloading %1%").arg(j.pct >= 0 ? j.pct : 0)
        if (j.stage === "install") return qsTr("Installing…")
        if (j.stage === "confirm") return j.steps > 1 ? qsTr("Tap Install on the system prompt (%1 of %2)").arg(j.step).arg(j.steps)
                                                      : qsTr("Tap Install on the system prompt")
        return ""
    }
    function statusText(a) {
        if (a.job) return jobText(a.job)
        if (a.status === "update") return qsTr("%1 → %2").arg(a.installed).arg(a.latest)
        if (a.status === "current") return qsTr("Installed · %1").arg(a.installed)
        if (a.status === "installed") return qsTr("Installed · %1").arg(a.installed)
        if (a.status === "unavailable") return a.why || qsTr("Not released yet")
        if (a.status === "unknown") return qsTr("Press 5 to check GitHub")
        return a.summary
    }
    function chipText(a) {
        if (a.job) return a.job.stage === "download" && a.job.pct >= 0 ? a.job.pct + "%" : "…"
        if (a.status === "update") return qsTr("Update")
        if (a.status === "get") return qsTr("Get")
        if (a.status === "current" || a.status === "installed") return "✓"
        return ""
    }
    function actionText(a) {
        if (a.status === "update") return qsTr("Update to %1").arg(a.latest)
        if (a.status === "get") return qsTr("Install %1").arg(a.latest)
        if (a.status === "current") return qsTr("Reinstall %1").arg(a.latest)
        return ""
    }
}
