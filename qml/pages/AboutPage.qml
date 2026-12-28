import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

ListPage {
    id: page
    title: qsTr("About")
    description: "Store8020 " + Store.version
    t9Enabled: false
    menuOnZero: false
    showThumbs: false
    Component.onCompleted: {
        addRow({ itemId: "a", title: qsTr("Apps for the Commodore Callback 8020"), subtitle: qsTr("Installed and updated straight from GitHub") })
        addRow({ itemId: "b", title: "github.com/TECH4NEWBS-STORE/store8020", subtitle: qsTr("Source, issues and the app list") })
        addRow({ itemId: "c", title: qsTr("Phone: %1").arg(Store.arch), subtitle: qsTr("Packages are picked for this") })
        addRow({ itemId: "d", title: qsTr("Keys"), subtitle: qsTr("OK open · 5 check · 0 or Options menu · Back close") })
        addRow({ itemId: "e", title: qsTr("MIT license"), subtitle: "© 2026 TECH4NEWBS" })
    }
    onDigitPressed: if (digit === 0) goBack()
    onActivated: toast(item.subtitle)
}
