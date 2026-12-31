# What Nahimic does, and how Linhimic does it

Examined: Nahimic app 1.10.15.0, NahimicAPO4API.dll 4.17.0.0 and driver package 5.0.9.0, on an MSI laptop with a Realtek ALC256 (`10EC:0256`, subsystem `146213E8`).

Method: reading shipped text files, names and type libraries in the DLLs, and calling the *read* functions of its registered settings interface. No code was decompiled or copied, and nothing was changed on Windows.

## Why it sounds different on Linux

Nahimic is not part of the sound card. It is software: three Windows audio plug-ins (stream, mode and endpoint effects, all in `NahimicAPO4.dll`) that process sound before the driver. Linux drives the same chip but has none of that processing, including the correction for the laptop's speakers.

## Observed: signal chain

`NahimicAPO4.dll` names its own stages. In order:

1. **Per application**: gain, noise reduction, upmix, clarity, downmix, reverb, head-related 3D filter, normalisation, limiter
2. **Per profile**: multiband compressor, bass boost, treble boost, equalizer
3. **Per device**: parametric EQ, correction filter (FFT convolution), device EQ, DRC, limiter, attenuator, clipper

## Observed: settings

The type library lists 463 settings, with defaults and ranges readable for most. The ones that shape the sound:

| Setting | Value |
|---|---|
| Bass boost centre | 80 Hz headphones, 125 Hz speakers, 250 Hz this laptop; 0.707 octave wide |
| Treble boost | 8 kHz, 0.707 octave |
| Voice boost | 500 to 4000 Hz |
| Loudness compressor | threshold -36 dB, reference -12 dB, rate 0.5, split at 200 Hz, release 150 / 50 ms |
| Upmix | bass below 177 Hz kept apart, 50 ms smoothing |
| 7.1 speaker angles | ±30°, 0°, ±90°, ±150° |
| Reverb | -10 dB in every profile |
| Limiter times | attack 2.5 / 10 / 500 ms, release 25 / 100 / 2000 ms |
| Microphone noise floor | 0.0316 (-30 dB) |

| Profile | Surround | Loudness | Voice | Bass | Treble |
|---|---|---|---|---|---|
| Music | on | on | +4 | +6 | +4 |
| Movie | on | on | +6 | +4 | off |
| Communication | off | on | +8 | +2 | +4 |
| Gaming | on | off | +6 | +4 | +3 |
| Smart | off | off | off | off | off |

These are the values stored on this PC, so any slider moved in the Windows app is included. The Music equalizer, for example, holds the "Dynamic" preset.

## Observed: this laptop's speaker correction

A 2048-tap filter, the same for left and right:

| Hz | 40 | 63 | 100 | 160 | 250 | 400 | 630 | 1k | 1.6k | 2.5k | 4k | 6.3k | 10k | 16k |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dB | -27 | -13 | -0.5 | +6.9 | +7.9 | +4.8 | -0.8 | -3.8 | +0.9 | +0.3 | -0.8 | +3.8 | +8.3 | +5.2 |

The sample rate is not stated in the data; 48 kHz is assumed.

## Inferred

- **Compressor curve.** Taken as gain = rate × (reference − level) above the threshold. It fits every stored band: the one with threshold = reference and rate 1 becomes an exact limiter.
- **Voice clarity acts on the centre.** It sits after the upmix stage.

## Where Linhimic differs

It matches Nahimic's structure and settings, not its output sample for sample. The two have not been compared by recording.

| Part | Linhimic |
|---|---|
| Virtual surround | Own spherical-head model. Nahimic's measured head filters are its property and are not included |
| Surround type | Five variants of that model: head size, speaker angles, rear shading and surround level. Type 1 is the standard one. Windows offers five head filters; these are not copies of them |
| Night mode | A steeper compressor (reference -24 dB, rate 0.75) and a -9 dBFS ceiling. Own design |
| Upmix, reverb, limiter, noise suppression | Own designs using the timings above |
| Equalizer | Band gains are solved so that the response equals the sliders; bandwidth is a design choice |
| Echo cancellation | PipeWire's WebRTC module |
| Speaker correction | For subsystem `146213E8` only: a minimum-phase filter computed at start from the 14 rounded points above, level below 40 Hz and above 16 kHz. The original filter's phase and fine detail are not reproduced |
| Smart | Picks Communication, Gaming, Movie or Music from the applications playing (role, name, program), in that order, and holds the choice for 4 seconds. How Windows chooses was not examined |
| Easy Surround | A second PipeWire process takes the rear and side channels from our device to the second one, with a delay. Stereo material: a copy of the front. The two devices have separate clocks, so set the delay by ear |
| Sound Sharing | A loopback from what the first device plays to the second one |
| Sound Tracker | A radar in the control panel, from the loudness of each channel. Stereo sources give a left to right position only. It is not drawn over games |

Not included: per-application profiles, beamforming, lateral sound cancellation on the microphone, Nahimic's volume-dependent attenuator, and an on-screen overlay.

## Tests

`make check` measures the engine and tests the app logic. `tests/integration.sh` plays audio through a real PipeWire session with simulated cards. `tests/install_test.sh` installs the `.deb` or `.rpm` on a clean system with systemd. `tests/gui_shot.py` clicks through the control panel on a virtual screen. They ran on PipeWire 1.0.5 (Ubuntu 24.04) and 1.6.12 (Fedora). Physical sound hardware was not tested.
