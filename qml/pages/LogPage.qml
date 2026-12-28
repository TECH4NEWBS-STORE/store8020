import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

// The install log, newest first. OK on the top row clears it.
ListPage {
    id: page
    title: qsTr("Install log")
    t9Enabled: false
    menuOnZero: false
    showThumbs: false
    loading: true
    emptyText: qsTr("Nothing logged yet")

    function load() {
        loading = true
        Store.call("read_log", [], function (lines) {
            items.clear()
            if (lines.length > 0) addRow({ kind: "action", itemId: "clear", title: qsTr("Clear the log") })
            for (var i = lines.length - 1; i >= 0; i--) {
                var l = lines[i]
                addRow({ itemId: "l" + i, title: l.substring(20), subtitle: l.substring(0, 19) })
            }
            loading = false
        }, function (e) { fail(e) })
    }
    Component.onCompleted: load()
    onDigitPressed: if (digit === 0) goBack()
    onActivated: {
        if (item.itemId === "clear") Store.call("clear_log", [], function () { page.load() })
        else toast(item.title)
    }
}
