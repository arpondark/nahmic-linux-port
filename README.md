# Linhimic

Nahimic-style audio enhancement for Linux. It works with any sound card PipeWire supports: built-in, USB, Bluetooth and HDMI.

![Control panel](docs/screenshot.png)

| Playback | Microphone |
|---|---|
| Virtual surround (headphones and speakers, stereo and 7.1) | Noise suppression |
| Smart loudness with night mode, voice clarity, bass boost, treble enhancer | Voice stabilizer |
| 10-band equalizer with 13 presets | Noise gate |
| Speaker correction, volume boost, clipping protection | Echo cancellation |

There are five profiles: Music, Movie, Communication, Gaming and Smart. Smart picks one of the other four from the programs that are playing. The microphone has two: Chat and Conference.

The control panel also has:

- **Easy Surround:** a second device, such as a Bluetooth speaker behind you, plays the rear channels.
- **Sound Sharing:** two devices, such as two headphones, play the same sound.
- **Sound Tracker:** a radar that shows which direction a game's sounds come from.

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

## Speaker correction

A correction filter fixes the tone of a set of speakers. It can make a big difference on a laptop.

- **MSI laptops with Realtek ALC256 (subsystem 146213E8):** built in, nothing to do. It is a close copy of the published curve in [docs/FINDINGS.md](docs/FINDINGS.md), not the original filter.
- **Other hardware:** there is no built-in correction, because another laptop's curve would sound wrong. You can load your own.

**Your own filter** is an impulse response in a WAV file: up to about 1 second, mono or stereo, 16, 24 or 32 bit integer or 32 or 64 bit float, 8 to 384 kHz. Music and other recordings are refused. Choose it on the Settings page, or:

```sh
linhimic correction filter.wav
linhimic scope all        # use it on every output; the default is internal (laptop speakers)
linhimic correction remove
```

You can make one for any speakers or headphones with a measuring microphone and a program such as [REW](https://www.roomeqwizard.com): export the correction as an impulse response. If your laptop came with Nahimic on Windows, you can also take its filter from there, with [Python](https://www.python.org) installed on Windows, from the source code folder:

```sh
python tools/export_windows_tuning.py my-laptop
```

Then copy `my-laptop/correction.wav` to Linux and load it. That filter belongs to the laptop's maker, so please don't share it.

## Use

Pick your sound card in the system's sound settings as usual. Linhimic attaches to it and becomes the default again. Newly connected USB, Bluetooth and headphone devices are picked up automatically.

```sh
linhimic status            # what is active now
linhimic profile Gaming
linhimic bass 6            # dB; also: treble, voice, surround, loudness
linhimic eq "heavy bass"   # a preset; `linhimic eq list` shows all
linhimic toggle            # everything on or off; handy as a keyboard shortcut
linhimic type 3            # surround type, 1 to 5
linhimic night on          # quieter loud parts
linhimic mic on            # also: mic chat, mic conference
linhimic surround71 on     # 7.1 for games
linhimic devices           # names for the next two
linhimic easy NAME --delay 40 --front -3   # rear speaker; `linhimic easy off`
linhimic share NAME        # second listener; `linhimic share off`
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

Written from scratch and MIT-licensed. It contains no Nahimic code or artwork. The bundled font, Saira Extra Condensed, is under the SIL Open Font License. [docs/FINDINGS.md](docs/FINDINGS.md) explains what was learned from the Windows version and where this one differs. Nahimic is a trademark of its owner; this project is not affiliated with it.

The profile and preset values in `data/profiles.json` were read from the Windows app.
