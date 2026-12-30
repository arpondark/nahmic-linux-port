Nahimic-style audio enhancement for Linux: virtual surround, smart loudness, voice clarity, bass and treble, a 10-band equalizer and microphone cleanup. It works with any sound card PipeWire supports.

| System | Download | Install |
|---|---|---|
| Fedora | the `.rpm` file | `sudo dnf install ./linhimic-*.x86_64.rpm` |
| Ubuntu 22.10+, Mint 22+, Debian 12+ | the `.deb` file | `sudo apt install ./linhimic_*_amd64.deb` |

Then start it and open **Linhimic** from the applications menu:

```sh
systemctl --user daemon-reload
systemctl --user enable --now linhimic
```

Both packages are for 64-bit Intel and AMD computers. They are tested on Fedora 45 and Ubuntu 24.04 with simulated sound cards; real hardware is still untested, so please report how it goes. `linhimic doctor` helps when there is no sound.

This is an independent project written from scratch, not affiliated with Nahimic.
