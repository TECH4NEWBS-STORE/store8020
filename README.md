<p align="center"><img src="logo-preview.png" width="128" alt="Store8020 logo"></p>

<h1 align="center">Store8020</h1>

An app store for the Commodore Callback 8020 (Sailfish OS, 480×640, D-pad). It installs
[Weather](https://github.com/TECH4NEWBS-STORE/weather8020), [Podcasts](https://github.com/TECH4NEWBS-STORE/pod8020),
[Music](https://github.com/TECH4NEWBS-STORE/music8020) and [Tasks](https://github.com/TECH4NEWBS-STORE/tasks8020)
straight from their GitHub releases, checks for updates and updates them, and itself, with one press.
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
- The installed version comes from `rpm -q`.
- Installing: first quietly with `pkcon install-local`. If the phone refuses that, the RPM is handed to
  Sailfish's own installer and you tap **Install**. The store remembers which way works
  (Menu → Install: Automatic / Quiet only / System installer). Menu → Install log shows what happened.
- The app runs outside the Sailjail sandbox (`Sandboxing=Disabled`), like Storeman and Chum, because
  installing packages isn't possible from inside it.

## Keys
Up/Down move · OK open the app's page (OK again installs) · 5 check GitHub · 1 top ·
0 or Options menu · Back closes the store. App page: Down past the buttons scrolls the text, Left/Back returns.

## Adding an app
Add an entry to `apps.json` (`id`, `name`, `package`, `repo`, `summary`, `description`, `icon`) and make sure
the app's GitHub releases carry the RPM as an asset named `<package>-<version>-<release>.<arch>.rpm`.

## Build / test
- `./build.sh` → `dist/harbour-store8020-<version>-1.noarch.rpm` (podman, Fedora image with rpm-build).
  Version lives in `rpm/harbour-store8020.spec` and `python/store8020.py` (the build checks they match).
- `test/run.sh` runs the whole flow headless in a Qt 5.6 + PyOtherSide container against the real GitHub
  releases, with `rpm`, `pkcon` and the Sailfish installer faked (`test/fake`). Screenshots in `test/out/`.
- `tools/make_icon.py` draws the icon.

MIT license.
