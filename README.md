# TuxMeeter

A mixer for Linux in the style of Voicemeeter Potato. It creates virtual inputs and outputs in PipeWire, so you can route each app and microphone to any combination of headphones, speakers and virtual microphones for Discord, OBS or your game. Every channel gets a parametric EQ and an effect chain like in EasyEffects.

> **Linux only.** TuxMeeter is built on PipeWire. On Windows, use the original [Voicemeeter](https://vb-audio.com/Voicemeeter/).
>
> Unofficial project, not affiliated with VB-Audio.

![Screenshot](docs/screenshot.png)

## Features

- **3 hardware inputs** for microphones and audio interfaces
- **5 virtual inputs** `TuxMeeter-V1` to `V5` (Desktop, Browser, Music, Game, Voice chat). Assign programs like Firefox or Spotify with **Apps …**; TuxMeeter remembers the assignment and moves the app back every time it starts
- **5 hardware outputs** A1–A5 for headphones, speakers, headsets …
- **3 virtual outputs** `TuxMeeter-B1` to `B3`, which show up as microphones in Discord, OBS etc.
- Routing matrix on every input, faders from −60 to +12 dB, mute, solo and level meters
- **Monitoring**: switch on the headphone button on any input or virtual output to hear it on an output of your choice at its own volume
- **Start at login** hidden in the tray, close to tray, single instance
- **Hide unused channels**; hidden virtual channels also disappear from the system sound settings
- **Live status**: which device is the system default, which assigned apps are playing, and an animated device reload that shows what it found
- **Parametric EQ** with up to 32 bands and preamp on every channel and output (bell, shelves, high-/low-/band-pass, notch) with a frequency response curve
- **Effect chain** on every channel and output with 24 effects in the style of EasyEffects (compressor, gate, noise reduction, deesser, reverb, pitch …), reorderable and bypassable
- **Import and export** of EQ presets (TuxMeeter, Equalizer APO / AutoEQ, EasyEffects), effect chains (TuxMeeter, EasyEffects) and the complete mixer settings
- **Import of Voicemeeter settings** (Standard, Banana, Potato) to move your Windows setup over
- Dark, light and system theme; the window fits itself to the channels you show
- **Updates itself**: the AppImage finds new releases and installs them with one click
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

## Effects

Click **FX** on a channel to open its effect chain. **+ Add effect** opens a searchable list; drag effects to change their order and untick one to bypass it.

| Group | Effects |
|---|---|
| Dynamics | Compressor, Expander, Gate, Limiter, Maximizer, Automatic gain control, Deesser, Multiband compressor, Multiband gate |
| Tone | Filter, Bass enhancer, Bass loudness, Exciter, Crystalizer, Crusher |
| Time & space | Delay, Reverb, Pitch, Convolver (impulse responses as WAV) |
| Voice | Voice denoiser (RNNoise), Noise reduction |
| Utility | Volume, Stereo tools, Crossfeed, Voice suppressor |

The EQ is part of the chain as its own entry (Equalizer) – drag it to decide whether it runs before or after the effects, e.g. EQ first and a limiter last like in EasyEffects. Everything runs before the fader. All effects are computed inside TuxMeeter, so nothing else needs to be installed. **Voice denoiser (RNNoise)** uses the same neural network as EasyEffects and also removes keyboard and mouse clicks; it mutes everything that isn't speech, so put it first in a microphone chain. The AppImage ships RNNoise. With the install script or from source it comes from the `pyrnnoise` package (`pip install --user --no-deps pyrnnoise`); without it the effect shows a hint and lets audio through. **Noise reduction** only removes steady noise like fans or hum.

A few EasyEffects effects are not included because they need external libraries: echo cancellation, Deep Noise Remover, autotune and the speech processor.

![Effects](docs/effects.png)

## Presets

| What | Where | Formats |
|---|---|---|
| EQ | **EQ → Import … / Export …** | TuxMeeter (`.json`), Equalizer APO and [AutoEQ](https://github.com/jaakkopasanen/AutoEq) `ParametricEQ.txt`, EasyEffects presets (import) |
| Effect chain | **FX → Import … / Export …** | TuxMeeter (`.json`), EasyEffects presets (import) |
| Everything | **File → Import settings … / Export settings …** | TuxMeeter (`.json`) |

Presets are saved to `~/.config/tuxmeeter/presets` by default. When you import an EasyEffects preset, its equalizer goes into the EQ and the supported plugins become effects; plugins without a counterpart are skipped.

![Equalizer](docs/equalizer.png)

## Channels and status

- **Hide channels** you don't use under *Audio → Channels …* (Ctrl+K), with the **Channels …** button or by right-clicking a channel. On first start HW3, A3–A5 and B3 are hidden. A hidden virtual channel (e.g. `TuxMeeter-V3`) is removed from PipeWire, so it no longer shows up in the system sound settings or in apps. Tick it again to bring it back.
- **Default device**: virtual channels show **✓ Default** when they are the system-wide default output or microphone; otherwise the button sets them as default. TuxMeeter remembers that choice and makes the virtual device the default again every time it starts, because the device doesn't exist while TuxMeeter isn't running. Hardware channels show **★** under their name when their device is the system default.
- **Apps**: below **Apps (n) …** you see the assigned programs; a green dot means the program is playing right now, a grey one means it is assigned but silent.
- **Reload devices** (F5) shows a spinner while it searches and then how many inputs and outputs it found, plus newly connected or removed devices. Hover over the button to see the current default devices.

## Hearing yourself

Every input and every virtual output has a headphone button. Channels with it switched on are played on the output chosen under **Listen on** in the toolbar, at the volume set next to it. That way you hear your microphone with its EQ and effects, or exactly what Discord gets on B1, without changing the routing.

The monitor signal is taken before the channel fader, so you still hear yourself when you pull the fader down; muting the channel also mutes the monitor. *Audio → Stop listening on all channels* (Ctrl+L) switches every headphone button off at once.

## Solo

The **S** button on an input mutes all other inputs while it is on, like *Solo* in Voicemeeter. You can solo several inputs at once; the inputs muted by solo show an orange **MUTE** frame. *Audio → Turn off solo on all channels* (Ctrl+Shift+S) switches them all off again.

## Autostart and tray

- *File → Start at login* (also in the tray menu) adds TuxMeeter to your desktop's autostart. It then starts hidden in the tray, and waits for PipeWire if it isn't ready yet.
- Closing the window keeps TuxMeeter running in the tray; quit it from the tray menu or with *File → Quit*. You can turn that off under *View → Minimize to tray on close*.
- Starting TuxMeeter a second time brings the running window to the front. If the one you start is newer (e.g. you downloaded a new AppImage by hand), the old one quits and the new one takes over.
- If you move the AppImage, the autostart entry is updated the next time you start it.

## Updates

The AppImage checks GitHub for a new release a few seconds after it starts. If there is one, it asks whether to install it: TuxMeeter downloads the new AppImage, checks it against the release checksum, replaces the old file and restarts. If the file name contains the version, the new file gets the new version in its name, and the menu entry and the autostart entry are moved to it.

- *Help → Check for updates …* checks right away
- *Help → Check for updates at start* turns the automatic check off
- *Help → Show AppImage in file manager* opens the folder the AppImage is in (with `install.sh`: *Show installation folder*)
- *Skip this version* hides an update until the next one comes out
- When TuxMeeter starts hidden in the tray, the update shows up as a tray notification and the dialog opens when you open the window
- Installed with `install.sh`, TuxMeeter only tells you about the new version; update it the same way you installed it

## Coming from Voicemeeter

In Voicemeeter, save your settings with *Menu → Save Settings*. In TuxMeeter, open *File → Import Voicemeeter settings …* and pick that `.xml` file. TuxMeeter shows what it will import and restarts afterwards.

| Voicemeeter | TuxMeeter |
|---|---|
| Hardware inputs with a device | HW1–HW3, matched to your Linux devices by name |
| Virtual inputs, and hardware inputs without a device (e.g. a strip called “Spotify”) | V1–V5; a strip named like a program gets that program assigned under **Apps …** |
| A1–A5, B1–B3 | A1–A5, B1–B3 |
| Labels, routing, faders, mute, solo, mono | the same |
| Channels without a device or name | hidden (show them under *Audio → Channels …*) |
| Channel EQ and bus EQ | EQ |
| Monitor bus | Listen on |
| Compressor, gate, denoiser, input gain, pitch, karaoke | effects in the channel's FX chain |

Device names differ between Windows and Linux. TuxMeeter matches them by their words (“Headset (Razer Kraken V3 HyperS” finds “Razer Kraken V3 HyperSense”) and lists the ones it couldn't match so you can pick them by hand. Reverb/delay sends, VBAN, MIDI mappings and the recorder are not imported.

## Typical setup

| Channel | Source | Routing |
|---|---|---|
| HW1 Microphone | Rode | B1 (Discord), B2 (stream) |
| V1 Desktop | system default (*Set as default*) | A1, B2 |
| V2 Browser | Firefox | A1 |
| V3 Music | Spotify | A2, B2 |

In Discord, pick `TuxMeeter-B1` as the input device and turn off Discord's noise suppression, otherwise it filters out music and sounds.

## Window and theme

- *View → Theme* switches between dark, light and *System*, which follows the light/dark setting of your desktop
- The window is as wide as the channels you show. Hide channels and it shrinks; you can still make it narrower and scroll sideways. *View → Fit window to channels* (Ctrl+0) brings it back to the full width. TuxMeeter remembers the window size

![Light theme with fewer channels](docs/screenshot-light.png)

## Language

Switch it under *View → Language*. The default language is English; changing it requires a restart (the app offers to do that for you).

## Files

- Settings: `~/.config/tuxmeeter/config.json`
- Presets: `~/.config/tuxmeeter/presets`
- All virtual devices are removed again when TuxMeeter quits
- If quitting ever hangs, TuxMeeter ends itself after a few seconds and writes where it got stuck to `~/.cache/tuxmeeter/shutdown.log`

## Tips

- Buffer: TuxMeeter runs the audio graph at 512 samples (~10 ms) by default, because its effects are computed in Python. If you hear crackling and the Xruns counter in the status bar goes up, pick a larger size under *Audio → Buffer size*; *Automatic* lets other apps choose (lower latency, but more likely to crackle)
- Apps only show up in the *Apps …* list while they are playing audio. Once assigned, they stay saved
- The status bar shows the DSP load. Reverb, convolver and noise reduction are the most demanding effects; if the load gets close to 100 %, raise the buffer as described above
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
git tag v0.8.1
git push origin v0.8.1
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
├── effects/        effect implementations (dynamics, tone, space, spectral)
├── presets.py      import/export of EQ presets, effect chains and settings
├── voicemeeter.py  import of Voicemeeter settings
├── updater.py      update check and AppImage self-update
├── engine.py       JACK client
├── mixer.py        mixing, routing and monitoring
├── pipewire.py     virtual devices, links and app assignment
├── resources/      app icon
└── ui/
    ├── window.py     main window
    ├── strip.py      channel strip
    ├── channels_dialog.py  show and hide channels
    ├── eq_dialog.py  EQ window
    ├── effects_dialog.py  effect chain, effect picker and parameters
    ├── files.py      file dialogs for presets
    ├── tray.py       tray icon
    ├── locate.py     show the AppImage or install folder in the file manager
    ├── update.py     update dialog
    ├── widgets.py    fader, level meter, EQ curve
    ├── icons.py      SVG icons
    └── style.py      stylesheet and themes
```

### Adding a translation

1. Copy `src/tuxmeeter/locales/de.json` to `<code>.json` (e.g. `fr.json`)
2. Set `_language_name` and translate the values. Keep `{placeholders}` unchanged
3. Run `pytest`. It checks that every string is translated and the placeholders match

The new language shows up under *View → Language* automatically.

## Contributing

Bug reports and ideas are welcome as issues. If you want to change something yourself:

1. Fork the repository
2. Create a branch: `git checkout -b feature/your-feature`
3. Commit your changes: `git commit -m 'Add your feature'`
4. Push the branch: `git push origin feature/your-feature`
5. Open a pull request

How to run it locally is described under [Development](#development). For bigger changes, please open an issue first so we can talk about it.

## License

This project is licensed under the **Creative Commons Attribution-NonCommercial-ShareAlike (CC BY-NC-SA)** License.

- **License**: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)

By contributing, you agree that your contributions will be licensed under the same license.

The AppImage bundles [RNNoise](https://gitlab.xiph.org/xiph/rnnoise) (BSD-3-Clause, © Xiph.Org Foundation, Jean-Marc Valin) from the `pyrnnoise` package.

## Contact

Have questions or found a bug?
- Open an issue on GitHub
- Or reach out to me at [justin.lys26@gmail.com](mailto:justin.lys26@gmail.com)
