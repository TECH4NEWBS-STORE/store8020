import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

ListPage {
    id: page
    title: qsTr("Menu")
    description: qsTr("App Store %1").arg(Store.version)
    t9Enabled: false
    menuOnZero: false

    function methodName(m) {
        if (m === "pkcon") return qsTr("Quiet only")
        if (m === "installer") return qsTr("System installer")
        return qsTr("Automatic")
    }
    function methodHint() {
        var m = Store.settings.method || "auto"
        if (m === "pkcon") return qsTr("Installs without asking; fails if the phone won't allow it")
        if (m === "installer") return qsTr("Sailfish asks you to tap Install each time")
        var w = Store.settings.works
        return w === "pkcon" ? qsTr("Quiet install works on this phone")
             : w === "installer" ? qsTr("This phone needs a tap on Install")
             : qsTr("Tries a quiet install, else the system installer")
    }
    function sprite(n) { return "image://theme/icon-m-" + n }
    function build() {
        items.clear()
        addRow({ itemId: "check", title: qsTr("Check for updates"), subtitle: qsTr("Key 5 · checked %1").arg(Store.ago(Store.settings.lastCheck)), icon: sprite("refresh") })
        addRow({ itemId: "all", title: qsTr("Update all"), subtitle: Store.updates > 0 ? qsTr("%1 waiting").arg(Store.updates) : qsTr("Everything is up to date"),
                 icon: sprite("cloud-download"), dim: Store.updates === 0 })
        addRow({ itemId: "method", title: qsTr("Install: %1").arg(methodName(Store.settings.method)), subtitle: methodHint(), icon: sprite("developer-mode") })
        addRow({ itemId: "auto", title: qsTr("Check when opened: %1").arg(Store.settings.autoCheck !== false ? qsTr("on") : qsTr("off")),
                 subtitle: qsTr("At most every 30 minutes"), icon: sprite("sync") })
        addRow({ itemId: "log", title: qsTr("Install log"), subtitle: qsTr("What happened during installs"), icon: sprite("document") })
        addRow({ itemId: "about", title: qsTr("About"), subtitle: "Store8020 " + Store.version + " · " + Store.arch, icon: sprite("about") })
    }
    Component.onCompleted: build()
    Connections { target: Store; onSettingsChanged: { var i = page.list.currentIndex; page.build(); page.list.currentIndex = i } }

    onDigitPressed: if (digit === 0) goBack()
    onActivated: {
        var id = item.itemId
        if (id === "check") { Store.check(); pageStack.pop() }
        else if (id === "all") { if (Store.updates > 0) { Store.updateAll(); pageStack.pop() } else toast(qsTr("Everything is up to date")) }
        else if (id === "method") {
            var order = ["auto", "pkcon", "installer"]
            var i = order.indexOf(Store.settings.method || "auto")
            Store.setSetting("method", order[(i + 1) % order.length])
        }
        else if (id === "auto") Store.setSetting("autoCheck", Store.settings.autoCheck === false)
        else if (id === "log") pageStack.push(Qt.resolvedUrl("LogPage.qml"))
        else if (id === "about") pageStack.push(Qt.resolvedUrl("AboutPage.qml"))
    }
}
