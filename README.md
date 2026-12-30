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

## Install on Ubuntu, Mint or Debian

You need Ubuntu 22.10+, Mint 22+ or Debian 12+. Copy this whole folder to the Linux machine (a USB stick is fine), open a terminal in it, and run:

```sh
sudo apt install ./dist/linhimic_1.0.0_amd64.deb
systemctl --user daemon-reload
systemctl --user enable --now linhimic
```

Then open **Linhimic** from the applications menu. It starts by itself at every login.

### On the MSI laptop this was made on

Load the correction filter for its built-in speakers. This makes the biggest difference:

```sh
linhimic correction my-laptop/correction.wav
```

It is used only while the laptop's own speakers are playing. For another laptop with Nahimic on Windows, make its filter with `python tools/export_windows_tuning.py my-laptop`.

## Other distributions

`./install.sh` builds and installs on Fedora, Arch, openSUSE and Debian-based systems, including ARM.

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

Run `linhimic doctor`. If it finds no sound card, the problem is below Linhimic: many recent Intel laptops need `sudo apt install firmware-sof-signed` and a reboot.

To check whether Linhimic is the cause, run `systemctl --user stop linhimic`. The sound goes straight to the card again.

## Remove

```sh
sudo apt remove linhimic
rm -r ~/.config/linhimic
```

## About

Written from scratch and MIT-licensed. It contains no Nahimic code. [docs/FINDINGS.md](docs/FINDINGS.md) explains what was learned from the Windows version and where this one differs. Nahimic is a trademark of its owner; this project is not affiliated with it.

`my-laptop/correction.wav` is the laptop maker's own measurement. Keep it for your machine and leave it out if you publish this project. The profile and preset values in `data/profiles.json` were also read from the Windows app.
