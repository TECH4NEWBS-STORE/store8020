#!/bin/sh
# Builds the noarch RPM. Run on the host: ./build.sh  (uses podman)
set -e
cd "$(dirname "$0")"
if [ -z "$IN_BUILD" ]; then
  podman image exists store8020-build || podman build -t store8020-build -f Containerfile .
  exec podman run --rm -e IN_BUILD=1 -v "$PWD":/src:Z store8020-build sh /src/build.sh
fi
V=$(sed -n 's/^Version: *//p' /src/rpm/harbour-store8020.spec)
PV=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' /src/python/store8020.py)
[ "$V" = "$PV" ] || { echo "spec says $V but python/store8020.py says $PV"; exit 1; }
W=/tmp/rpmbuild
D=/tmp/harbour-store8020-$V
rm -rf $W $D
mkdir -p $W/SOURCES $D
cp -r /src/qml /src/python /src/harbour-store8020.desktop $D/
cp /src/apps.json $D/python/apps.json          # offline fallback for the app list
python3 /src/tools/make_icon.py $D >/dev/null
find $D -name '__pycache__' -prune -exec rm -rf {} +
rm -f $D/logo-preview.png
tar -C /tmp -czf $W/SOURCES/harbour-store8020-$V.tar.gz harbour-store8020-$V
rpmbuild --define "_topdir $W" -bb /src/rpm/harbour-store8020.spec
mkdir -p /src/dist
cp $W/RPMS/noarch/*.rpm /src/dist/
echo "built: $(ls /src/dist)"
