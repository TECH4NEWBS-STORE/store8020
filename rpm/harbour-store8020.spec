Name:       harbour-store8020
Summary:    App Store for the Commodore Callback 8020 apps
Version:    0.2.2
Release:    1
License:    MIT
BuildArch:  noarch
URL:        https://github.com/TECH4NEWBS-STORE/store8020
Source0:    %{name}-%{version}.tar.gz
Requires:   sailfishsilica-qt5 >= 0.10.9
Requires:   libsailfishapp-launcher
Requires:   pyotherside-qml-plugin-python3-qt5

# Keep the package readable by Sailfish's older rpm.
%define _binary_payload w9.gzdio
%define _source_payload w9.gzdio
%define _build_id_links none
%global debug_package %{nil}
%global __brp_mangle_shebangs %{nil}
%global __python %{nil}
%global __os_install_post %{nil}

%description
Store8020 ("App Store" on the phone) installs the apps made for the
Commodore Callback 8020 (Weather, Podcasts, Music, Tasks) straight from
their GitHub releases, checks for updates and updates them, and itself,
with one press. Built for the 480x640 screen and D-pad navigation.

%prep
%setup -q

%build

%install
mkdir -p %{buildroot}%{_datadir}/%{name}
cp -r qml python %{buildroot}%{_datadir}/%{name}/
install -D -m 644 %{name}.desktop %{buildroot}%{_datadir}/applications/%{name}.desktop
for s in 86 108 128 172 256; do
  install -D -m 644 icons/$s.png %{buildroot}%{_datadir}/icons/hicolor/${s}x${s}/apps/%{name}.png
done

%files
%defattr(-,root,root,-)
%{_datadir}/%{name}
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/*/apps/%{name}.png

%changelog
* Mon Dec 28 2026 Store8020 - 0.2.2-1
- Sailfish OS 5.3: use the newest Chum folder there is (5.2) until Chum opens one for 5.3

* Mon Dec 28 2026 Store8020 - 0.2.1-1
- After an upgrade, check again at once instead of showing the older store's app list

* Mon Dec 28 2026 Store8020 - 0.2.0-1
- Apps from Chum, the Sailfish community repository, with the libraries they need
- First Chum app: Pure Maps (with mapboxgl-qml, qmaplibregl, s2geometry)
- Downloads from Chum are checked against the repository checksums

* Mon Dec 28 2026 Store8020 - 0.1.1-1
- Yellow icon (#fccc19) with the same soft gradient as the other 8020 apps

* Mon Dec 28 2026 Store8020 - 0.1.0-1
- First test build: install and update Weather, Podcasts, Music and Tasks from GitHub
