import QtQuick 2.0
import Sailfish.Silica 1.0
import "."

// One app in the store list: icon, name, status line, a short chip on the right
// (Get / Update / ✓ / 42%) and a progress bar while downloading.
// Model roles as in ListPage.rowData; progress: -1 none, -2 busy, 0..100.
ListItem {
    id: row

    readonly property bool isCurrent: ListView.isCurrentItem
    readonly property bool isAction: model.kind === "action"

    width: ListView.view ? ListView.view.width : 0
    contentHeight: isAction ? Theme.itemSizeSmall : Theme.itemSizeMedium

    onClicked: {
        ListView.view.currentIndex = index
        ListView.view.forceActiveFocus()
        ListView.view.activated(index)
    }

    Rectangle {
        width: Theme.paddingSmall
        height: parent.height
        color: Theme.highlightColor
        visible: row.isCurrent
    }

    Item {
        id: thumb
        x: Theme.horizontalPageMargin - Theme.paddingSmall
        width: row.isAction ? Theme.iconSizeMedium : Theme.itemSizeMedium - Theme.paddingMedium * 2
        height: width
        anchors.verticalCenter: parent.verticalCenter
        Image {
            anchors.centerIn: parent
            visible: !model.art && !!model.icon
            source: model.icon ? model.icon + "?" + (row.isCurrent ? Theme.highlightColor : Theme.primaryColor) : ""
            sourceSize.width: Theme.iconSizeMedium
            sourceSize.height: Theme.iconSizeMedium
        }
        Image {
            anchors.fill: parent
            visible: !!model.art
            source: model.art || ""
            fillMode: Image.PreserveAspectFit
            sourceSize.width: width
            sourceSize.height: height
            smooth: true
            opacity: model.dim && !row.isCurrent ? 0.5 : 1
        }
    }

    Column {
        anchors {
            left: thumb.right; leftMargin: Theme.paddingMedium
            right: chipLabel.left; rightMargin: Theme.paddingSmall
            verticalCenter: parent.verticalCenter
        }
        opacity: model.dim && !row.isCurrent ? 0.6 : 1
        Label {
            width: parent.width
            text: model.title
            truncationMode: TruncationMode.Fade
            font.pixelSize: Theme.fontSizeMedium
            font.bold: row.isCurrent || row.isAction
            color: (row.isCurrent || row.highlighted) ? Theme.highlightColor : Theme.primaryColor
        }
        Label {
            width: parent.width
            text: model.subtitle
            visible: text.length > 0
            truncationMode: TruncationMode.Fade
            font.pixelSize: Theme.fontSizeExtraSmall
            color: (row.isCurrent || row.highlighted) ? Theme.secondaryHighlightColor : Theme.secondaryColor
        }
        Item { width: 1; height: bar.visible ? Theme.paddingSmall : 0 }
        Rectangle {
            id: bar
            visible: model.progress !== -1
            width: parent.width; height: Math.max(3, Theme.paddingSmall / 2)
            radius: height / 2
            color: Theme.rgba(Theme.highlightColor, 0.25)
            Rectangle {
                id: fill
                height: parent.height; radius: parent.radius
                color: Theme.highlightColor
                width: model.progress >= 0 ? parent.width * model.progress / 100 : parent.width / 4
                x: 0
                SequentialAnimation on x {
                    running: bar.visible && model.progress === -2
                    loops: Animation.Infinite
                    NumberAnimation { from: 0; to: bar.width - fill.width; duration: 900; easing.type: Easing.InOutQuad }
                    NumberAnimation { from: bar.width - fill.width; to: 0; duration: 900; easing.type: Easing.InOutQuad }
                }
            }
        }
    }

    Label {
        id: chipLabel
        anchors { right: parent.right; rightMargin: Theme.horizontalPageMargin; verticalCenter: parent.verticalCenter }
        text: model.chip || ""
        width: text.length > 0 ? implicitWidth : 0
        font.pixelSize: Theme.fontSizeSmall
        font.bold: model.chipColor !== ""
        color: model.chipColor ? model.chipColor : (row.isCurrent ? Theme.highlightColor : Theme.secondaryColor)
    }
}
