#!/bin/sh
# Installs Linhimic from source on Ubuntu, Debian, Mint, Fedora, Arch or openSUSE.
# Run as your normal user; it asks for your password when it needs it.
set -e
cd "$(dirname "$0")"
[ "$(id -u)" != 0 ] || { echo "Run this as your normal user, not as root."; exit 1; }
if command -v apt-get >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y build-essential pipewire pipewire-bin pipewire-pulse wireplumber pulseaudio-utils python3 python3-gi python3-gi-cairo gir1.2-gtk-4.0
    sudo apt-get install -y firmware-sof-signed || true
elif command -v dnf >/dev/null; then
    sudo dnf install -y gcc make pipewire pipewire-utils pipewire-pulseaudio wireplumber pulseaudio-utils python3 python3-gobject python3-cairo gtk4 alsa-sof-firmware
elif command -v pacman >/dev/null; then
    sudo pacman -S --needed gcc make pipewire pipewire-pulse wireplumber libpulse python python-gobject python-cairo gtk4 sof-firmware
elif command -v zypper >/dev/null; then
    sudo zypper install -y gcc make pipewire pipewire-tools pipewire-pulseaudio wireplumber pulseaudio-utils python3 python3-gobject python3-gobject-cairo python3-cairo gtk4 typelib-1_0-Gtk-4_0 sof-firmware
else
    echo "Unknown distribution. Install a C compiler, make, PipeWire, WirePlumber, pactl, PyGObject, pycairo and GTK 4, then run: make && sudo make install"
    exit 1
fi
make
sudo make install PREFIX=/usr/local UNITDIR=/etc/systemd/user
systemctl --user daemon-reload
systemctl --user enable --now linhimic.service
echo
echo "Installed. Open \"Linhimic\" from your applications menu."
