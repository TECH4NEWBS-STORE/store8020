#!/bin/sh
# Headless UI test in a Qt 5.6 + PyOtherSide container (same Qt as Sailfish OS).
# Uses the real GitHub releases; rpm, pkcon and the Sailfish installer are faked
# (test/fake). Starts with the cache an older store (0.1.x) leaves behind. Screenshots land in test/out/, the log in test/out/log.txt.
cd "$(dirname "$0")"
./prepare.sh
mkdir -p out && rm -f out/*.png out/log.txt
podman run --rm -v "$PWD":/t:Z -v "$PWD/out":/out:Z -w /t \
  -e LANG=C.UTF-8 -e SSL_CERT_FILE=/t/ca.pem -e STORE8020_DATA=/tmp/d -e STORE8020_CACHE=/tmp/c \
  -e STORE8020_ARCH=aarch64 -e STORE8020_OSVER=5.3.0.27 -e STORE8020_CATALOG=/t/python/apps.json -e FAKE_DIR=/tmp/fake -e FAKE_REFUSE=tasks8020 \
  -e PATH=/t/fake:/usr/local/bin:/usr/bin:/bin \
  localhost/pod8020-qt56 sh -c "dbus-uuidgen > /etc/machine-id; mkdir -p /tmp/fake; \
    printf 'harbour-weather8020 0.1.1-1\nharbour-pod8020 0.1.9-1\ns2geometry 0.11.1-1.3.1.bso\n' > /tmp/fake/db; \
    printf 'libs2.so.0()(64bit) s2geometry\ns2geometry s2geometry\n' > /tmp/fake/provides; \
    mkdir -p /tmp/c /tmp/d; python3 -c 'import json,time; json.dump({\"catalog\": [a for a in json.load(open(\"/t/python/apps.json\"))[\"apps\"] if a.get(\"repo\")]}, open(\"/tmp/c/state.json\", \"w\")); json.dump({\"lastCheck\": int(time.time()) - 60}, open(\"/tmp/d/settings.json\", \"w\"))'; \
    timeout ${T:-600} xvfb-run -a -s \"-screen 0 1024x768x24 +extension GLX +render\" stdbuf -oL -eL \
    /usr/lib64/qt5/bin/qmltestrunner -import /t/stubs -input run.qml > /out/log.txt 2>&1; echo EXIT \$?; \
    echo '--- calls'; cat /tmp/fake/calls; echo '--- db'; cat /tmp/fake/db; echo '--- provides'; wc -l < /tmp/fake/provides; echo '--- install.log'; cat /tmp/d/install.log"
