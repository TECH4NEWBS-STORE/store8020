#!/bin/sh
# Headless UI test in a Qt 5.6 + PyOtherSide container (same Qt as Sailfish OS).
# Uses the real GitHub releases; rpm, pkcon and the Sailfish installer are faked
# (test/fake). Starts with the cache an older store (0.1.x) leaves behind. Two parts
# run at the same time, each in its own container: "flow" (the live app list) and "chum"
# (the list plus test/chum-app.json). Screenshots and log.txt land in test/out/<part>/.
cd "$(dirname "$0")"
./prepare.sh
python3 -c 'import json; d = json.load(open("../apps.json")); d["apps"].append(json.load(open("chum-app.json"))); json.dump(d, open("python/apps-chum.json", "w"))'
rm -rf out && mkdir -p out/flow out/chum

part() {  # name, app list, app whose quiet install is refused
  podman run --rm -v "$PWD":/t:z -v "$PWD/out/$1":/out:z -w /t \
    -e PART="$1" -e LANG=C.UTF-8 -e SSL_CERT_FILE=/t/ca.pem -e STORE8020_DATA=/tmp/d -e STORE8020_CACHE=/tmp/c -e PYTHONDONTWRITEBYTECODE=1 \
    -e STORE8020_ARCH=aarch64 -e STORE8020_OSVER=5.3.0.27 -e STORE8020_CATALOG="/t/python/$2" -e FAKE_DIR=/tmp/fake -e FAKE_REFUSE="$3" \
    -e PATH=/t/fake:/usr/local/bin:/usr/bin:/bin \
    localhost/pod8020-qt56 sh -c "dbus-uuidgen > /etc/machine-id; mkdir -p /tmp/fake; \
      printf 'harbour-weather8020 0.1.1-1\nharbour-pod8020 0.1.9-1\ns2geometry 0.11.1-1.3.1.bso\n' > /tmp/fake/db; \
      printf 'libs2.so.0()(64bit) s2geometry\ns2geometry s2geometry\n' > /tmp/fake/provides; \
      mkdir -p /tmp/c /tmp/d; python3 -c 'import json,time; json.dump({\"catalog\": [a for a in json.load(open(\"/t/python/apps.json\"))[\"apps\"] if a.get(\"repo\")]}, open(\"/tmp/c/state.json\", \"w\")); json.dump({\"lastCheck\": int(time.time()) - 60}, open(\"/tmp/d/settings.json\", \"w\"))'; \
      timeout ${T:-600} xvfb-run -a -s \"-screen 0 1024x768x24 +extension GLX +render\" stdbuf -oL -eL \
      /usr/lib64/qt5/bin/qmltestrunner -import /t/stubs -input run.qml flow::test_\$PART > /out/log.txt 2>&1; r=\$?; echo EXIT \$r; \
      echo '--- calls'; cat /tmp/fake/calls; echo '--- db'; cat /tmp/fake/db; echo '--- install.log'; cat /tmp/d/install.log; exit \$r" > "out/$1/after.txt" 2>&1
}

part flow apps.json tasks8020 & f=$!
part chum apps-chum.json harbour-pure-maps & c=$!
bad=0
wait $f || bad=1
wait $c || bad=1
for p in flow chum; do echo "===== $p"; grep -E '^(PASS|FAIL|Totals)|Loc:|Actual|Expected' out/$p/log.txt; cat out/$p/after.txt; done
exit $bad
