#!/bin/sh
# Copies the app into test/app and swaps Silica-only bits for stub-friendly values.
set -e
cd "$(dirname "$0")"
rm -rf app && mkdir app && cp -r ../qml/. app/
find app -name '*.qml' | while read f; do
  sed -i -e 's/PageStatus\.Active/2/g' -e 's/Orientation\.Portrait/1/g' \
         -e 's/TruncationMode\.Fade/1/g' -e 's/BusyIndicatorSize\.[A-Za-z]*/0/g' \
         -e '/EnterKey\./d' -e 's/FadeAnimation {}/NumberAnimation { duration: 150 }/g' "$f"
done
# PyBridge imports python from ../../python relative to components/
rm -rf python && mkdir -p python && cp ../python/*.py python/ && cp ../apps.json python/
ln -sfn app qml   # the backend looks for bundled icons in ../qml/images/apps
python3 ../tools/make_icon.py /tmp/store8020-icon >/dev/null && cp /tmp/store8020-icon/qml/images/store.png app/images/
