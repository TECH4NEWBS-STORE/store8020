import QtQuick 2.0
import io.thp.pyotherside 1.3
import "."

// Loaded by Store.qml through a Loader so a missing PyOtherSide shows a message instead of crashing.
Python {
    id: py

    function api(name, args, cb) {
        call("store8020.api", [name, args || []], function (res) { if (cb) cb(res) })
    }

    Component.onCompleted: {
        setHandler("log", function (msg) { console.log("store8020: " + msg) })
        setHandler("job", function (j) { Store._onJob(j) })
        setHandler("jobDone", function (r) { Store._onJobDone(r) })
        addImportPath(Qt.resolvedUrl("../../python"))
        importModule("store8020", function () { Store._ready() })
    }
    onError: Store._pyError(traceback)
}
