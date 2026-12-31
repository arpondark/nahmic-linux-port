#!/bin/sh
# Builds dist/linhimic_<version>_<arch>.deb. Needs gcc, make and dpkg-deb.
set -e
cd "$(dirname "$0")/.."
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' app/linhimic/__init__.py)
ARCH=$(dpkg --print-architecture)
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT
chmod 755 "$ROOT"
make -s
make -s install PREFIX=/usr DESTDIR="$ROOT"
strip --strip-unneeded "$ROOT/usr/lib/linhimic/linhimic.so"
install -Dm644 LICENSE "$ROOT/usr/share/doc/linhimic/copyright"
# the bundled font has its own licence
{ printf '\n---\n\nFiles in /usr/share/linhimic/linhimic/ui/fonts are under the SIL Open Font License 1.1 (OFL-1.1):\n\n'
  cat app/linhimic/ui/fonts/OFL.txt; } >> "$ROOT/usr/share/doc/linhimic/copyright"
install -d "$ROOT/DEBIAN" dist
cat > "$ROOT/DEBIAN/control" <<EOF
Package: linhimic
Version: $VERSION
Architecture: $ARCH
Maintainer: Linhimic <linhimic@localhost>
Installed-Size: $(du -sk "$ROOT/usr" | cut -f1)
Depends: libc6 (>= 2.29), pipewire (>= 0.3.48), pipewire-bin, pipewire-pulse, wireplumber, pulseaudio-utils (>= 15.99), python3 (>= 3.9), python3-gi, python3-gi-cairo, gir1.2-gtk-4.0
Recommends: firmware-sof-signed
Section: sound
Priority: optional
Description: Audio enhancement for Linux
 Virtual surround, smart loudness, voice clarity, bass and treble boost, a
 ten-band equalizer, speaker correction and microphone cleanup for every
 sound card that PipeWire supports.
EOF
cat > "$ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ] && command -v systemctl >/dev/null; then
    systemctl --global enable linhimic.service >/dev/null 2>&1 || true
fi
EOF
cat > "$ROOT/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] && command -v systemctl >/dev/null; then
    systemctl --global disable linhimic.service >/dev/null 2>&1 || true
fi
find /usr/share/linhimic -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
EOF
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/prerm"
dpkg-deb --root-owner-group --build "$ROOT" "dist/linhimic_${VERSION}_${ARCH}.deb"
