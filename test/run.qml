import QtQuick 2.0
import QtTest 1.0
import "app/components"

// Weather 0.1.1 and Podcasts 0.1.9 start "installed" (fake rpm db), so both have updates.
Item {
    id: root
    width: 480; height: 640

    Loader { id: appLoader; anchors.fill: parent; active: false; source: "app/harbour-store8020.qml" }
    Loader { id: coverLoader; active: false; x: 0; y: 0; width: 234; height: 374; source: "app/cover/CoverPage.qml" }

    TestCase {
        id: tc
        name: "flow"
        when: windowShown

        property int shot: 0
        function tv(fn, t) { var e = 0; t = t || 5000; while (!fn() && e < t) { wait(100); e += 100 } verify(fn(), "timed out") }
        function snap(name) {
            wait(500)
            var done = false
            root.grabToImage(function (r) { r.saveToFile("/out/" + (++tc.shot < 10 ? "0" : "") + tc.shot + "-" + name + ".png"); done = true })
            tv(function () { return done }, 5000)
        }
        function ps() { return appLoader.item.pageStack }
        function cur() { return ps().currentPage }
        function log(msg) { console.warn("### " + msg + " | depth=" + ps().depth + " title=" + (cur().title || "?") + " rows=" + (cur().items ? cur().items.count : "-")) }
        function rowIds() { var a = []; for (var i = 0; i < cur().items.count; i++) a.push(cur().items.get(i).itemId); return a.join(",") }
        function app(id) { return Store.appById(id) }
        function goRow(id) {
            var ids = rowIds().split(",")
            var i = ids.indexOf(id)
            verify(i >= 0, "row " + id + " in " + ids)
            keyClick(Qt.Key_1); wait(100)
            for (var k = 0; k < i; k++) keyClick(Qt.Key_Down)
            wait(200)
            compare(cur().items.get(cur().list.currentIndex).itemId, id)
        }

        function test_flow() {
            appLoader.active = true
            tv(function () { return appLoader.status === Loader.Ready && ps().depth === 1 }, 5000)
            tv(function () { return Store.ready }, 10000)
            // first start checks GitHub by itself
            tv(function () { return Store.checking }, 5000)
            tv(function () { return !Store.checking }, 60000)
            wait(800)
            log("home " + rowIds())
            snap("home")
            compare(app("weather8020").status, "update")
            compare(app("pod8020").status, "update")
            compare(app("music8020").status, "get")
            compare(app("tasks8020").status, "get")
            compare(rowIds().split(",")[0], "all")
            verify(app("tasks8020").size > 0, "tasks has an aarch64 package")

            // ----- Music: open its page, OK installs quietly (pkcon allowed) -----
            goRow("music8020")
            keyClick(Qt.Key_Return); wait(500)
            log("music page " + JSON.stringify(cur().actions))
            snap("music-page")
            compare(cur().actions[0], "install")
            keyClick(Qt.Key_Return)
            tv(function () { return !!app("music8020").job }, 3000)
            wait(150); snap("music-installing")
            tv(function () { return !app("music8020").job }, 60000)
            wait(300)
            compare(app("music8020").status, "current")
            compare(Store.settings.works, "pkcon")
            log("music done " + JSON.stringify(cur().actions))
            snap("music-installed")
            compare(cur().actions.indexOf("open") >= 0, true)

            // Down past the buttons scrolls the text, Back returns home
            keyClick(Qt.Key_Down); keyClick(Qt.Key_Down); wait(300)
            snap("music-notes")
            keyClick(Qt.Key_Left); wait(500)
            compare(ps().depth, 1)

            // ----- Tasks: the phone refuses the quiet install -> Sailfish installer -----
            goRow("tasks8020")
            keyClick(Qt.Key_Return); wait(400)
            keyClick(Qt.Key_Return)
            tv(function () { return app("tasks8020").job && app("tasks8020").job.stage === "confirm" }, 60000)
            wait(200)
            log("tasks confirm " + JSON.stringify(cur().actions))
            snap("tasks-confirm")
            compare(cur().actions[0], "reopen")
            tv(function () { return !app("tasks8020").job }, 30000)
            wait(300)
            compare(app("tasks8020").status, "current")
            compare(Store.settings.works, "installer")
            snap("tasks-installed")
            keyClick(Qt.Key_Left); wait(500)

            // ----- Update all: goes straight to the installer now -----
            log("before update all " + rowIds())
            goRow("all")
            keyClick(Qt.Key_Return)
            tv(function () { return !!app("weather8020").job && !!app("pod8020").job }, 3000)
            wait(600); snap("update-all")
            tv(function () { return !app("weather8020").job && !app("pod8020").job }, 90000)
            wait(500)
            log("after update all " + rowIds())
            compare(app("weather8020").status, "current")
            compare(app("pod8020").status, "current")
            compare(Store.updates, 0)
            compare(rowIds().indexOf("all"), -1)
            snap("all-current")

            // ----- Back on the home screen is left to Sailfish (not accepted) -----
            keyClick(Qt.Key_Escape); wait(400)
            compare(ps().depth, 1)

            // ----- menu, log, about -----
            keyClick(Qt.Key_0); wait(400)
            log("menu"); snap("menu")
            keyClick(Qt.Key_Down); keyClick(Qt.Key_Down); keyClick(Qt.Key_Return); wait(300)
            compare(Store.settings.method, "pkcon")
            keyClick(Qt.Key_Return); wait(300)
            compare(Store.settings.method, "installer")
            keyClick(Qt.Key_Return); wait(300)
            compare(Store.settings.method, "auto")
            keyClick(Qt.Key_Down); keyClick(Qt.Key_Down); keyClick(Qt.Key_Return)
            tv(function () { return cur().title === "Install log" && !cur().loading }, 5000)
            log("log"); snap("log")
            keyClick(Qt.Key_Left); wait(400)
            keyClick(Qt.Key_Down); keyClick(Qt.Key_Return); wait(400)
            log("about"); snap("about")
            keyClick(Qt.Key_Left); wait(400)
            keyClick(Qt.Key_0); wait(400)
            compare(ps().depth, 1)

            // ----- the App Store itself: not on GitHub yet -----
            compare(app("store8020").status, "unavailable")
            goRow("store8020")
            keyClick(Qt.Key_Return); wait(400)
            log("self " + JSON.stringify(cur().actions)); snap("self")
            keyClick(Qt.Key_Left); wait(400)

            // ----- cover -----
            appLoader.active = false
            coverLoader.active = true
            tv(function () { return coverLoader.status === Loader.Ready }, 3000)
            snap("cover")
        }
    }
}
