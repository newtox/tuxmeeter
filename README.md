# TuxMeeter

A mixer for Linux in the style of Voicemeeter Potato. It creates virtual inputs and outputs in PipeWire, so you can route each app and microphone to any combination of headphones, speakers and virtual microphones for Discord, OBS or your game, with an EQ on every channel.

> **Linux only.** TuxMeeter is built on PipeWire. On Windows, use the original [Voicemeeter](https://vb-audio.com/Voicemeeter/).
>
> Unofficial project, not affiliated with VB-Audio.

![Screenshot](docs/screenshot.png)

## Features

- **3 hardware inputs** for microphones and audio interfaces
- **3 virtual inputs** `TuxMeeter-V1` to `V3` (Desktop, Browser, Music). Assign programs like Firefox or Spotify with **Apps …**; TuxMeeter remembers the assignment and moves the app back every time it starts
- **5 hardware outputs** A1–A5 for headphones, speakers, headsets …
- **3 virtual outputs** `TuxMeeter-B1` to `B3`, which show up as microphones in Discord, OBS etc.
- Routing matrix on every input, faders from −60 to +12 dB, mute and level meters
- **5-band parametric EQ** on every channel and output (bell, low/high shelf, high-/low-pass) with a frequency response curve
- English and German interface

## Requirements

- Linux with PipeWire (including `pipewire-pulse` and `pipewire-jack`)
- `pactl` (package `pulseaudio-utils`), `pw-link` and `pw-dump` (package `pipewire-utils`), `pw-jack` (package `pipewire-jack-audio-connection-kit`)
- Python ≥ 3.10 with PySide6, NumPy, SciPy and JACK-Client – only when not using the AppImage

On Fedora/Nobara:

```bash
sudo dnf install pulseaudio-utils pipewire-utils pipewire-jack-audio-connection-kit
```

## Installation

### AppImage (recommended)

1. Download `TuxMeeter-<version>-x86_64.AppImage` from the [latest release](https://github.com/newtox/tuxmeeter/releases/latest)
2. Make it executable and start it:

```bash
chmod +x TuxMeeter-*-x86_64.AppImage
./TuxMeeter-*-x86_64.AppImage
```

Or right-click the file → *Properties → Permissions → Is executable*, then double-click it.

On first start the app offers to add itself to your application menu (also available under *File → Add to application menu*). Python, Qt, NumPy and SciPy are bundled; only the audio tools listed under [Requirements](#requirements) come from your system.

Tip: rename the file to `TuxMeeter.AppImage` and keep it in a fixed place such as `~/Applications`. Then the menu entry keeps working when you replace it with a newer version.

### Install script (Fedora/Nobara)

1. Download `tuxmeeter-<version>.tar.gz` from the [latest release](https://github.com/newtox/tuxmeeter/releases/latest)
2. Extract it and run the installer:

```bash
tar xzf tuxmeeter-*.tar.gz
cd tuxmeeter-*/
./install.sh
```

### From the repository

```bash
git clone https://github.com/newtox/tuxmeeter.git
cd tuxmeeter
./install.sh
```

The script installs missing packages with `dnf`, copies the program to `~/.local/share/tuxmeeter`, creates the `tuxmeeter` command in `~/.local/bin` and adds an entry to your application menu.

To update, run `./install.sh` from a newer release (or after `git pull`). Uninstall with `./install.sh --uninstall`.

### pipx

```bash
pipx install git+https://github.com/newtox/tuxmeeter.git
```

### Run without installing

```bash
PYTHONPATH=src python3 -m tuxmeeter
```

TuxMeeter restarts itself through `pw-jack`, so its audio engine runs directly as a PipeWire client.

## Typical setup

| Channel | Source | Routing |
|---|---|---|
| HW1 Microphone | Rode | B1 (Discord), B2 (stream) |
| V1 Desktop | system default (*Set as default*) | A1, B2 |
| V2 Browser | Firefox | A1 |
| V3 Music | Spotify | A2, B2 |

In Discord, pick `TuxMeeter-B1` as the input device and turn off Discord's noise suppression, otherwise it filters out music and sounds.

## Language

Switch it under *View → Language*. The default language is English; changing it requires a restart (the app offers to do that for you).

## Files

- Settings: `~/.config/tuxmeeter/config.json`
- All virtual devices are removed again when TuxMeeter quits

## Tips

- Buffer: 512 samples at 48 kHz (~10 ms). If you hear crackling, start with `PIPEWIRE_LATENCY=1024/48000 tuxmeeter`
- Apps only show up in the *Apps …* list while they are playing audio. Once assigned, they stay saved
- Connections you make manually in qpwgraph are kept. TuxMeeter only removes links it created itself

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check .
pytest
```

### Releasing a new version

1. Bump `__version__` in `src/tuxmeeter/__init__.py` and commit
2. Tag and push:

```bash
git tag v0.1.0
git push origin v0.1.0
```

GitHub Actions runs the tests, builds the AppImage and the source archive, and publishes the release with generated notes.

To try a build without releasing, start the *Release* workflow manually under *Actions → Release → Run workflow*. The AppImage is then attached to the workflow run as an artifact.

### Building the AppImage locally

```bash
pip install python-appimage
./packaging/build-appimage.sh
```

The result lands in `dist/`. The script bundles Python, PySide6, NumPy and SciPy, removes the Qt modules the app doesn't use and packs everything with `appimagetool`.

### Project structure

```
src/tuxmeeter/
├── __main__.py     entry point, restart through pw-jack
├── app.py          startup and cleanup
├── desktop_entry.py  application menu entry for the AppImage
├── constants.py    channels, device names, defaults
├── config.py       loading/saving settings
├── labels.py       default channel names and EQ band types
├── i18n.py         translations
├── locales/        translation files (de.json, …)
├── dsp.py          EQ filters and channel processing
├── engine.py       JACK client and mix engine
├── pipewire.py     virtual devices, links and app assignment
├── resources/      app icon
└── ui/
    ├── window.py     main window
    ├── strip.py      channel strip
    ├── eq_dialog.py  EQ window
    ├── widgets.py    fader, level meter, EQ curve
    └── style.py      stylesheet
```

### Adding a translation

1. Copy `src/tuxmeeter/locales/de.json` to `<code>.json` (e.g. `fr.json`)
2. Set `_language_name` and translate the values. Keep `{placeholders}` unchanged
3. Run `pytest`. It checks that every string is translated and the placeholders match

The new language shows up under *View → Language* automatically.

## License

This project is licensed under the **Creative Commons Attribution-NonCommercial-ShareAlike (CC BY-NC-SA)** License.

- **License**: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)

## Contact

Justin – justin.lys26@gmail.com
