# Linhimic

Nahimic-style audio enhancement for Linux. It works with any sound card PipeWire supports: built-in, USB, Bluetooth and HDMI.

![Control panel](docs/screenshot.png)

| Playback | Microphone |
|---|---|
| Virtual surround (headphones and speakers, stereo and 7.1) | Noise suppression |
| Smart loudness, voice clarity, bass boost, treble enhancer | Voice stabilizer |
| 10-band equalizer with 13 presets | Noise gate |
| Speaker correction, volume boost, clipping protection | Echo cancellation |

There are five profiles: Music, Movie, Communication, Gaming and Smart.

## Install

Download the file for your system from the [latest release](https://github.com/arpondark/nahmic-linux-port/releases/latest), then open a terminal in your Downloads folder. The packages are for 64-bit Intel and AMD computers.

**Fedora**

```sh
sudo dnf install ./linhimic-*.x86_64.rpm
```

**Ubuntu 22.10+, Mint 22+, Debian 12+**

```sh
sudo apt install ./linhimic_*_amd64.deb
```

**Then, on either one**, start it (from the next login it starts by itself):

```sh
systemctl --user daemon-reload
systemctl --user enable --now linhimic
```

Open **Linhimic** from the applications menu.

**Arch, openSUSE, ARM and others:** download the source code and run `sh install.sh`.

The packages are tested on Fedora 45 and Ubuntu 24.04 with simulated sound cards. Reports from real hardware are welcome.

## Laptop speaker correction

If your laptop came with Nahimic on Windows, it has a filter made for its speakers, and using it makes a big difference. Get it once on Windows, with [Python](https://www.python.org) installed, from the source code folder:

```sh
python tools/export_windows_tuning.py my-laptop
```

Copy `my-laptop/correction.wav` to Linux and load it:

```sh
linhimic correction correction.wav
```

It is used only while the laptop's own speakers are playing. The filter belongs to the laptop's maker, so please don't share it.

## Use

Pick your sound card in the system's sound settings as usual. Linhimic attaches to it and becomes the default again. Newly connected USB, Bluetooth and headphone devices are picked up automatically.

```sh
linhimic status            # what is active now
linhimic profile Gaming
linhimic bass 6            # dB; also: treble, voice, surround, loudness
linhimic eq "heavy bass"   # a preset; `linhimic eq list` shows all
linhimic toggle            # everything on or off; handy as a keyboard shortcut
linhimic mic on
linhimic surround71 on     # 7.1 for games
```

## If there is no sound

Run `linhimic doctor`. If it finds no sound card, the problem is below Linhimic: many recent Intel laptops need the package `alsa-sof-firmware` (Fedora) or `firmware-sof-signed` (Ubuntu, Debian) and a reboot.

To check whether Linhimic is the cause, run `systemctl --user stop linhimic`. The sound goes straight to the card again.

## Remove

```sh
sudo dnf remove linhimic    # Fedora
sudo apt remove linhimic    # Ubuntu, Mint, Debian
rm -r ~/.config/linhimic
```

## About

Written from scratch and MIT-licensed. It contains no Nahimic code. [docs/FINDINGS.md](docs/FINDINGS.md) explains what was learned from the Windows version and where this one differs. Nahimic is a trademark of its owner; this project is not affiliated with it.

The profile and preset values in `data/profiles.json` were read from the Windows app.
