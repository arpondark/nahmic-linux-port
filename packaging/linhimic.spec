Name:           linhimic
Version:        %{ver}
Release:        1
Summary:        Audio enhancement for Linux
# the program is MIT; the bundled font is under the SIL Open Font License
License:        MIT AND OFL-1.1
Source0:        linhimic-%{ver}.tar.gz
BuildRequires:  gcc, make, systemd-rpm-macros
Requires:       pipewire, pipewire-utils, pipewire-pulseaudio, wireplumber, pulseaudio-utils
Requires:       python3, python3-gobject, python3-cairo, gtk4, hicolor-icon-theme
Recommends:     alsa-sof-firmware
# The Python files are private to the program, so no debug split is needed.
%global debug_package %{nil}

%description
Virtual surround, smart loudness, voice clarity, bass and treble boost, a
ten-band equalizer, speaker correction and microphone cleanup for every
sound card that PipeWire supports.

%prep
%setup -q

%build
%make_build CFLAGS="%{optflags}" PREFIX=/usr

%install
%make_install PREFIX=/usr UNITDIR=%{_userunitdir}
strip --strip-unneeded %{buildroot}/usr/lib/linhimic/linhimic.so

%post
# Start it for every user at login, like the .deb does.
if [ $1 -eq 1 ]; then systemctl --global enable linhimic.service >/dev/null 2>&1 || :; fi

%preun
if [ $1 -eq 0 ]; then systemctl --global disable linhimic.service >/dev/null 2>&1 || :; fi

%files
%license LICENSE app/linhimic/ui/fonts/OFL.txt
%doc README.md
/usr/bin/linhimic
/usr/lib/linhimic/
/usr/share/linhimic/
%{_userunitdir}/linhimic.service
/usr/share/applications/linhimic.desktop
/usr/share/icons/hicolor/scalable/apps/linhimic.svg
