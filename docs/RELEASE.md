Linhimic 1.1.0 has a new control panel, laid out like the Windows app.

New:

- Easy Surround (rear sound on a second device), Sound Sharing and Sound Tracker
- Five surround types and a night mode
- Smart picks a profile from what is playing
- Two microphone profiles, Chat and Conference
- Built-in speaker correction for MSI laptops with Realtek ALC256 (146213E8), and import of your own filter for any hardware
- Your own "Try" sound, dark and light themes

| System | Download | Install |
|---|---|---|
| Fedora | the `.rpm` file | `sudo dnf install ./linhimic-*.x86_64.rpm` |
| Ubuntu 22.10+, Mint 22+, Debian 12+ | the `.deb` file | `sudo apt install ./linhimic_*_amd64.deb` |

Then start it and open **Linhimic** from the applications menu (after an upgrade, use `restart` instead of `enable --now`):

```sh
systemctl --user daemon-reload
systemctl --user enable --now linhimic
```

Your settings are kept. Both packages are for 64-bit Intel and AMD computers. They are tested on Fedora 45 and Ubuntu 24.04 with simulated sound cards; real hardware is still untested, so please report how it goes. `linhimic doctor` helps when there is no sound.

This is an independent project written from scratch, not affiliated with Nahimic.
