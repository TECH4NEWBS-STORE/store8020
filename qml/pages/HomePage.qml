import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

// The store: one row per app. OK opens the app's page (OK again installs),
// "Update all" updates everything, 5 checks GitHub, 0 / Options = menu,
// Back closes the app.
ListPage {
    id: page
    title: qsTr("App Store")
    description: Store.checking ? qsTr("Checking for updates…")
        : Store.updates > 0 ? (Store.updates === 1 ? qsTr("1 update · checked %1").arg(Store.ago(Store.settings.lastCheck))
                                                   : qsTr("%1 updates · checked %2").arg(Store.updates).arg(Store.ago(Store.settings.lastCheck)))
        : qsTr("Checked %1").arg(Store.ago(Store.settings.lastCheck))
    loading: Store.checking || !Store.ready
    backToSystem: true
    t9Enabled: false
    emptyText: Store.problem || qsTr("No apps yet")
    emptyHint: Store.problem ? "" : qsTr("Press 5 to check GitHub")
    rowDelegate: Component { AppDelegate {} }

    function progressOf(a) {
        if (!a.job) return -1
        if (a.job.stage === "download") return a.job.pct >= 0 ? a.job.pct : -2
        return -2
    }
    function appRow(a) {
        return { kind: "app", itemId: a.id, title: a.name, subtitle: Store.statusText(a),
                 chip: Store.chipText(a), chipColor: !a.job && (a.status === "update" || a.status === "get") ? String(Theme.highlightColor) : "",
                 art: a.icon, dim: a.status === "unavailable", progress: progressOf(a) }
    }
    function rows() {
        var out = []
        if (Store.selfUpdated)
            out.push({ kind: "action", itemId: "restart", title: qsTr("Restart App Store"),
                       subtitle: qsTr("Finishes its update"), icon: "image://theme/icon-m-refresh" })
        var n = 0, self = null, others = []
        for (var i = 0; i < Store.apps.length; i++) {
            var a = Store.apps[i]
            if (a.status === "update" && !a.job) n++
            if (a.self) self = a; else others.push(a)
        }
        if (n >= 2)
            out.push({ kind: "action", itemId: "all", title: qsTr("Update all (%1)").arg(n),
                       subtitle: qsTr("One after another"), icon: "image://theme/icon-m-cloud-download" })
        // the store's own update goes on top so it isn't missed
        if (self && (self.status === "update" || self.job)) out.push(appRow(self))
        for (var j = 0; j < others.length; j++) out.push(appRow(others[j]))
        if (self && !(self.status === "update" || self.job)) out.push(appRow(self))
        return out
    }
    function rebuild() {
        var r = rows()
        var keepId = items.count > 0 && list.currentIndex >= 0 ? items.get(list.currentIndex).itemId : ""
        // update in place when the shape is the same, so the focus bar doesn't jump
        var same = r.length === items.count
        for (var i = 0; same && i < r.length; i++) if (items.get(i).itemId !== r[i].itemId) same = false
        if (same) { for (var k = 0; k < r.length; k++) setRow(k, r[k]); return }
        items.clear()
        for (var j = 0; j < r.length; j++) addRow(r[j])
        var idx = keepId ? indexOfId(keepId) : -1
        list.currentIndex = idx >= 0 ? idx : 0
    }
    Connections { target: Store; onChanged: page.rebuild(); onSelfUpdatedChanged: page.rebuild() }
    Component.onCompleted: rebuild()

    onActivated: {
        if (item.itemId === "restart") Store.restartSelf()
        else if (item.itemId === "all") Store.updateAll()
        else pageStack.push(Qt.resolvedUrl("AppPage.qml"), { appId: item.itemId })
    }
    onOptionsRequested: openMenu()
    onDigitPressed: if (digit === 5) Store.check()
}
