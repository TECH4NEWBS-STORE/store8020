<p align="center"><img src="logo-preview.png" width="128" alt="Store8020 logo"></p>

<h1 align="center">Store8020</h1>

An app store for the Commodore Callback 8020 (Sailfish OS, 480×640, D-pad). It installs
[Weather](https://github.com/TECH4NEWBS-STORE/weather8020), [Podcasts](https://github.com/TECH4NEWBS-STORE/pod8020),
[Music](https://github.com/TECH4NEWBS-STORE/music8020), [Tasks](https://github.com/TECH4NEWBS-STORE/tasks8020),
[LocalSend](https://github.com/TECH4NEWBS-STORE/localsend8020), [Maps](https://github.com/TECH4NEWBS-STORE/maps8020),
[Faces](https://github.com/TECH4NEWBS-STORE/faces8020) and [Pigeon](https://github.com/TECH4NEWBS-STORE/pigeon8020)
straight from their GitHub releases, checks for updates and updates them, and itself, with one press.
It can also install community apps from [Chum](https://github.com/sailfishos-chum); none are listed at the moment.
QML + PyOtherSide.

<p>
  <img src="screenshots/home.png" width="200">
  <img src="screenshots/app.png" width="200">
  <img src="screenshots/updating.png" width="200">
  <img src="screenshots/menu.png" width="200">
</p>

## Install
On the phone the app is called **App Store**; the package is `harbour-store8020`.

Download the `.noarch.rpm` from [Releases](https://github.com/TECH4NEWBS-STORE/store8020/releases),
copy it to the phone and open it (Settings → Untrusted software must be allowed). You only do this once:
after that the App Store updates itself.

## How it works
- The app list is [`apps.json`](apps.json) in this repo, so a new app shows up without a new store release.
  A copy ships inside the RPM for when the phone is offline.
- For each app it reads the latest GitHub release and picks the `harbour-<app>-<version>-<release>.<arch>.rpm`
  asset that fits the phone (`noarch` or `aarch64`). Answers are cached with ETags, so checking doesn't use up
  GitHub's 60-requests-an-hour limit.
- Chum apps (`"source": "chum"`): the store reads the phone's Sailfish OS version, downloads the package list of
  `repo.sailfishos.org/obs/sailfishos:/chum/<major.minor>_<arch>/` (again only when it changed) and works out which of
  the app's libraries from Chum the phone is missing. Downloads are checked against the repository's SHA-256 sums. Libraries the phone has from Jolla's
  own repositories are left alone.
- The installed version comes from `rpm -q`.
- Installing: first quietly with `pkcon install-local`. If the phone refuses that, the RPM is handed to
  Sailfish's own installer and you tap **Install**. The store remembers which way works
  (Menu → Install: Automatic / Quiet only / System installer). Menu → Install log shows what happened.
  An app with several packages goes in one `pkcon` call, or one installer prompt per package, libraries first.
- The app runs outside the Sailjail sandbox (`Sandboxing=Disabled`), like Storeman and Chum, because
  installing packages isn't possible from inside it.

## Keys
Up/Down move · OK open the app's page (OK again installs) · 5 check GitHub · 1 top ·
0 or Options menu · Back closes the store. App page: Down past the buttons scrolls the text, Left/Back returns.

## Adding an app
- From GitHub releases: an entry in `apps.json` with `id`, `name`, `package`, `repo`, `summary`, `description`, `icon`;
  the releases must carry the RPM as an asset named `<package>-<version>-<release>.<arch>.rpm`.
- From Chum: the same without `repo`, with `"source": "chum"` (and `homepage`). The icon must be a PNG; for apps
  that only publish an SVG, put a rendered copy in `icons/apps/` (and in `qml/images/apps/`).
- Store 0.1.x ignores entries without `repo`, so Chum entries don't confuse older stores.

## Build / test
- `./build.sh` → `dist/harbour-store8020-<version>-1.noarch.rpm` (podman, Fedora image with rpm-build).
  Version lives in `rpm/harbour-store8020.spec` and `python/store8020.py` (the build checks they match).
- `test/run.sh` runs the whole flow headless in a Qt 5.6 + PyOtherSide container against the real GitHub
  releases, with `rpm`, `pkcon` and the Sailfish installer faked (`test/fake`). The Chum part uses Pure Maps
  (`test/chum-app.json`, not in the live list). Screenshots in `test/out/<part>/`.
- `tools/make_icon.py` draws the icon.

MIT license.
