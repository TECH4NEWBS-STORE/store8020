import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

// One app: icon, versions, Install / Update / Open, description and what's new.
// Keypad: Up/Down move between the buttons and then scroll the text, OK presses,
// Left or Back goes back, 5 checks GitHub again.
Page {
    id: page
    allowedOrientations: Orientation.Portrait

    property string appId: ""
    readonly property var app: { Store.apps; return Store.appById(appId) }
    readonly property var job: app ? app.job : null
    readonly property bool installed: !!app && app.installed !== ""

    // the buttons shown, in order
    readonly property var actions: {
        var a = []
        if (!app) return a
        if (job) {
            if (job.stage === "confirm") a.push("reopen", "cancel")
            else if (job.stage === "queued") a.push("cancel")
        } else if (app.status === "update" || app.status === "get") a.push("install")
        if (installed && !app.self && !job) a.push("open")
        if (app.self && Store.selfUpdated) a.push("restart")
        return a
    }
    property int sel: 0            // index in actions, or actions.length = reading the text
    onActionsChanged: { if (sel > actions.length) sel = actions.length; _focus() }

    function label(act) {
        if (act === "install") return Store.actionText(app)
        if (act === "open") return qsTr("Open")
        if (act === "cancel") return qsTr("Cancel")
        if (act === "reopen") return qsTr("Show the installer again")
        if (act === "restart") return qsTr("Restart App Store")
        return act
    }
    function hint(act) {
        if (act === "install") {
            var n = 0
            for (var i = 0; i < app.parts.length; i++) if (app.parts[i].needed) n++
            return Store.sizeText(app.size) + (n > 1 ? qsTr(" · %1 packages").arg(n) : "")
                + (app.self ? qsTr(" · the App Store restarts after") : "")
        }
        if (act === "reopen") return qsTr("If the Install prompt went away")
        return ""
    }
    function run(act) {
        if (act === "install") Store.install(appId)
        else if (act === "open") Store.openApp(appId)
        else if (act === "cancel") Store.cancel(appId)
        else if (act === "reopen" && job && job.file) Qt.openUrlExternally("file://" + job.file)
        else if (act === "restart") Store.restartSelf()
    }

    function _focus() {
        if (status !== PageStatus.Active) return
        var b = sel < actions.length ? buttonRepeater.itemAt(sel) : null
        if (b) b.forceActiveFocus(); else textCatcher.forceActiveFocus()
    }
    onStatusChanged: if (status === PageStatus.Active) _focus()

    function down() {
        if (sel < actions.length) {
            sel++
            _focus()
            if (sel === actions.length) scrollBy(Theme.itemSizeMedium)
        } else scrollBy(flick.height * 0.6)
    }
    function up() {
        if (sel === actions.length && flick.contentY > textTop() - Theme.paddingLarge) { scrollBy(-flick.height * 0.6); return }
        if (sel > 0) { sel--; _focus() }
        scrollTo(0)
    }
    function textTop() { return textColumn.y }
    function scrollBy(d) { scrollTo(flick.contentY + d) }
    function scrollTo(y) {
        scrollAnim.to = Math.max(0, Math.min(flick.contentHeight - flick.height, y))
        scrollAnim.restart()
    }

    function handleKey(event) {
        var k = event.key
        if (k === Qt.Key_Down) { down(); event.accepted = true }
        else if (k === Qt.Key_Up) { up(); event.accepted = true }
        else if (k === Qt.Key_Asterisk || k === Qt.Key_PageUp) { scrollBy(-flick.height * 0.9); event.accepted = true }
        else if (k === Qt.Key_NumberSign || k === Qt.Key_PageDown) { scrollBy(flick.height * 0.9); event.accepted = true }
        else if (k === Qt.Key_5) { Store.check(); event.accepted = true }
        else if (k === Qt.Key_Left || k === Qt.Key_Escape || k === Qt.Key_Back || k === Qt.Key_Backspace) event.accepted = true
    }
    function handleRelease(event) {
        var k = event.key
        if (event.isAutoRepeat) return
        if (k === Qt.Key_Left || k === Qt.Key_Escape || k === Qt.Key_Back || k === Qt.Key_Backspace) { event.accepted = true; goBack() }
    }

    // Back that cooperates with Sailfish's own back key (see ListPage.goBack).
    function goBack() { if (!backTimer.running) backTimer.start() }
    Timer {
        id: backTimer
        interval: 200
        onTriggered: {
            if (page.status === PageStatus.Active && !pageStack.busy && pageStack.currentPage === page && pageStack.depth > 1)
                pageStack.pop()
        }
    }

    function plainNotes(md) {
        var out = []
        var lines = String(md || "").replace(/\r/g, "").split("\n")
        for (var i = 0; i < lines.length; i++) {
            var l = lines[i]
            l = l.replace(/^#+\s*/, "").replace(/^\s*[-*+]\s+/, "• ").replace(/\*\*|__|`/g, "")
            l = l.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
            out.push(l)
        }
        return out.join("\n").replace(/\n{3,}/g, "\n\n").trim()
    }

    NumberAnimation { id: scrollAnim; target: flick; property: "contentY"; duration: 160; easing.type: Easing.OutQuad }

    SilicaFlickable {
        id: flick
        anchors.fill: parent
        contentHeight: content.height + Theme.paddingLarge * 2
        clip: true

        Column {
            id: content
            width: parent.width

            Item { width: 1; height: Theme.paddingLarge }

            Item {
                width: parent.width
                height: Math.max(icon.height, info.height)
                Image {
                    id: icon
                    x: Theme.horizontalPageMargin
                    width: Theme.itemSizeLarge; height: width
                    source: app ? app.icon : ""
                    sourceSize.width: width; sourceSize.height: height
                    fillMode: Image.PreserveAspectFit
                    smooth: true
                }
                Column {
                    id: info
                    anchors { left: icon.right; leftMargin: Theme.paddingLarge; right: parent.right; rightMargin: Theme.horizontalPageMargin
                              verticalCenter: icon.verticalCenter }
                    Label {
                        width: parent.width
                        text: app ? app.name : ""
                        font.pixelSize: Theme.fontSizeLarge
                        font.family: Theme.fontFamilyHeading
                        color: Theme.highlightColor
                        truncationMode: TruncationMode.Fade
                    }
                    Label {
                        width: parent.width
                        text: !app ? "" : app.installed ? qsTr("Installed: %1").arg(app.installed) : qsTr("Not installed")
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryHighlightColor
                    }
                    Label {
                        width: parent.width
                        text: !app ? "" : app.latest ? qsTr("Latest: %1").arg(app.latest) + (app.published ? " · " + app.published : "")
                                                     : app.status === "unavailable" ? (app.why || qsTr("Not released yet")) : qsTr("Latest: unknown")
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryHighlightColor
                    }
                }
            }

            Item { width: 1; height: Theme.paddingLarge }

            // download / install progress
            Column {
                width: parent.width
                visible: !!job
                spacing: Theme.paddingSmall
                Label {
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * x
                    text: Store.jobText(job)
                    color: Theme.highlightColor
                    font.pixelSize: Theme.fontSizeSmall
                    wrapMode: Text.Wrap
                }
                Rectangle {
                    id: bar
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * x; height: Theme.paddingSmall
                    radius: height / 2
                    color: Theme.rgba(Theme.highlightColor, 0.25)
                    readonly property bool exact: !!job && job.stage === "download" && job.pct >= 0
                    Rectangle {
                        id: fill
                        height: parent.height; radius: parent.radius
                        color: Theme.highlightColor
                        width: bar.exact ? bar.width * job.pct / 100 : bar.width / 4
                        SequentialAnimation on x {
                            running: !!job && !bar.exact
                            loops: Animation.Infinite
                            NumberAnimation { from: 0; to: bar.width - fill.width; duration: 900; easing.type: Easing.InOutQuad }
                            NumberAnimation { from: bar.width - fill.width; to: 0; duration: 900; easing.type: Easing.InOutQuad }
                        }
                    }
                }
                Item { width: 1; height: Theme.paddingMedium }
            }

            Repeater {
                id: buttonRepeater
                model: page.actions
                KeyButton {
                    text: page.label(modelData)
                    description: page.hint(modelData)
                    onActivated: page.run(modelData)
                    onStepLeft: page.goBack()
                    onActiveFocusChanged: if (activeFocus) page.sel = index
                    Keys.onReleased: page.handleRelease(event)
                }
            }

            Item { width: 1; height: Theme.paddingLarge }

            Column {
                id: textColumn
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                spacing: Theme.paddingMedium
                Label {
                    width: parent.width
                    text: app ? app.description : ""
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.primaryColor
                }
                Label {
                    width: parent.width
                    visible: !!app && app.notes !== ""
                    text: app ? qsTr("What's new in %1").arg(app.latest || app.tag) : ""
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.highlightColor
                }
                Label {
                    width: parent.width
                    visible: text !== ""
                    text: app ? page.plainNotes(app.notes) : ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryColor
                }
                Label {
                    width: parent.width
                    visible: !!app && app.parts.length > 1
                    text: qsTr("Packages")
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.highlightColor
                }
                Label {
                    width: parent.width
                    visible: !!app && app.parts.length > 1
                    text: {
                        if (!app) return ""
                        var l = []
                        for (var i = app.parts.length - 1; i >= 0; i--) {
                            var p = app.parts[i]
                            l.push("• " + p.package + " " + p.version + "  " + Store.sizeText(p.size) + (p.needed ? "" : qsTr(" (installed)")))
                        }
                        return l.join("\n")
                    }
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryColor
                }
                Label {
                    width: parent.width
                    text: Store.sourceText(app)
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeTiny
                    color: Theme.secondaryColor
                }
                Label {
                    width: parent.width
                    text: !app ? "" : app.page ? app.page.replace(/^https?:\/\//, "").replace(/\/releases\/tag\/.*$/, "") : "github.com/" + app.repo
                    font.pixelSize: Theme.fontSizeTiny
                    color: Theme.secondaryColor
                    truncationMode: TruncationMode.Fade
                }
            }
        }
        VerticalScrollDecorator { flickable: flick }
    }

    // focus holder while reading the text below the buttons
    Item {
        id: textCatcher
        focus: true
        Keys.onPressed: page.handleKey(event)
        Keys.onReleased: page.handleRelease(event)
    }
    // keys the buttons don't take (Up/Down etc.) bubble up to here
    Keys.onPressed: page.handleKey(event)

    Toast { id: toast }
    Connections {
        target: Store
        onMessage: if (page.status === PageStatus.Active) toast.show(text)
    }
}
