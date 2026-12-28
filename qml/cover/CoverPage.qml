import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

CoverBackground {
    readonly property var working: {
        for (var i = 0; i < Store.apps.length; i++) if (Store.apps[i].job) return Store.apps[i]
        return null
    }
    Column {
        anchors { left: parent.left; right: parent.right; margins: Theme.paddingLarge; verticalCenter: parent.verticalCenter }
        spacing: Theme.paddingSmall
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: "../images/store.png"
            width: Theme.iconSizeLarge !== undefined ? Theme.iconSizeLarge : 96; height: width
            sourceSize.width: width; sourceSize.height: height
        }
        Label {
            width: parent.width
            text: "App Store"
            color: Theme.highlightColor
            font.pixelSize: Theme.fontSizeSmall
            horizontalAlignment: Text.AlignHCenter
        }
        Label {
            width: parent.width
            text: working ? working.name + "\n" + Store.jobText(working.job)
                : Store.checking ? qsTr("Checking…")
                : Store.updates === 1 ? qsTr("1 update") : Store.updates > 1 ? qsTr("%1 updates").arg(Store.updates) : qsTr("Up to date")
            color: Theme.secondaryColor
            font.pixelSize: Theme.fontSizeExtraSmall
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }
    }
    CoverActionList {
        CoverAction {
            iconSource: "image://theme/icon-cover-refresh"
            onTriggered: Store.check()
        }
    }
}
