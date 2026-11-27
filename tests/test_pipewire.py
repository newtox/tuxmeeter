import pytest

from tuxmeeter.pipewire import split_lr


@pytest.mark.parametrize(("ports", "expected"), [
    (["mic:capture_FL", "mic:capture_FR"], ("mic:capture_FL", "mic:capture_FR")),
    (["mic:capture_FR", "mic:capture_FL"], ("mic:capture_FL", "mic:capture_FR")),
    (["mic:capture_MONO"], ("mic:capture_MONO", "mic:capture_MONO")),
    (["sink:playback_FL", "sink:playback_FR", "sink:playback_RL", "sink:playback_RR"],
     ("sink:playback_FL", "sink:playback_FR")),
    (["dev:capture_AUX0", "dev:capture_AUX1"], ("dev:capture_AUX0", "dev:capture_AUX1")),
    ([], (None, None)),
])
def test_split_lr(ports, expected):
    assert split_lr(ports) == expected


def test_virtual_devices_only_for_enabled_channels(monkeypatch):
    from tuxmeeter import pipewire
    from tuxmeeter.config import default_config

    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        if cmd[:2] == ["pactl", "load-module"]:
            return str(len(calls))
        if cmd[:2] == ["pactl", "get-default-sink"]:
            return "alsa_output.speakers"
        return ""

    monkeypatch.setattr(pipewire, "run", fake_run)
    monkeypatch.setattr(pipewire, "try_run", lambda cmd: calls.append(cmd) or True)
    cfg = default_config()
    cfg["inputs"]["V3"]["enabled"] = False
    cfg["buses"]["B3"]["enabled"] = False
    devices = pipewire.VirtualDevices()
    devices.create(cfg)
    assert sorted(devices.modules) == ["B1", "B2", "V1", "V2", "V4", "V5"]
    devices.set_enabled("V3", True)
    assert "V3" in devices.modules
    devices.set_enabled("V1", False)
    assert "V1" not in devices.modules
    assert ["pactl", "set-default-sink", "alsa_output.speakers"] in calls


@pytest.mark.parametrize(("props", "exe", "expected"), [
    ({"application.name": "Firefox", "application.process.binary": "firefox"}, "", ("firefox", "Firefox")),
    ({"application.name": "null", "application.process.binary": "null", "application.process.id": "42"},
     "Cyberpunk2077", ("Cyberpunk2077", "Cyberpunk2077")),
    ({"application.name": "(null)", "application.process.binary": "wine64-preloader"}, "eldenring",
     ("eldenring", "eldenring")),
    ({"application.name": "ALSA plug-in [hl2_linux]", "application.process.binary": "hl2_linux"}, "",
     ("hl2_linux", "hl2_linux")),
    ({"application.name": "", "node.name": "Minecraft"}, "", ("Minecraft", "Minecraft")),
    ({"application.name": "null"}, "", ("", "")),
])
def test_identify_app(props, exe, expected):
    from tuxmeeter.pipewire import identify_app

    assert identify_app(props, lambda _pid: exe) == expected


def test_process_name_finds_windows_executable(tmp_path, monkeypatch):
    from tuxmeeter import pipewire

    proc = tmp_path / "proc" / "7"
    proc.mkdir(parents=True)
    (proc / "cmdline").write_bytes(b"Z:\\home\\justin\\Games\\Game.exe\0--fullscreen\0")
    real_path = pipewire.Path
    monkeypatch.setattr(pipewire, "Path", lambda p: real_path(str(p).replace("/proc", str(tmp_path / "proc"))))
    assert pipewire.process_name(7) == "Game"
