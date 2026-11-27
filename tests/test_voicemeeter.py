import pytest

from tuxmeeter.voicemeeter import VoicemeeterError, import_voicemeeter, match_device


def strip(i, **attrs):
    base = {"mute": "0", "mono": "0", "EQon": "0", "dblevel": "0.00", "karaoke": "0", "busa": "0", "busa2": "0",
            "busa3": "0", "busa4": "0", "busa5": "0", "busb": "0", "busb2": "0", "busb3": "0"}
    base.update(attrs)
    return f"<Strip index='{i}' layout='0' " + " ".join(f"{k}='{v}'" for k, v in base.items()) + " />"


def cells(tag, index, values):
    out = []
    for channel in range(1, 3):
        for cell, (gain, freq, q, kind) in enumerate(values, 1):
            out.append(f"<{tag} index='{index}' channel='{channel}' cell='{cell}' EQon='1' EQtype='{kind}' "
                       f"dblevel='{gain}' freq='{freq}' Q='{q}' />")
    return "\n".join(out)


POTATO = f"""<?xml version="1.0" encoding="utf-8"?>
<VBAudioVoicemeeterSettings>
<VoiceMeeterDeviceConfiguration>
<InputDev index='1' type='1' name="Tischmikrofon (RØDE NT-USB+)" />
<InputDev index='2' name="-" />
<InputDev index='3' type='4' name="Digitale Audioschnittstelle (Valve VR Radio & HMD Mic)" />
<InputDev index='4' name="-" />
<InputDev index='5' name="-" />
<OutputDev index='1' type='1' name="Headset (Razer Kraken V3 HyperS" />
<OutputDev index='2' type='4' name="Index HMD (NVIDIA High Definition Audio)" />
<OutputDev index='3' name="-" />
<OutputDev index='4' name="-" />
<OutputDev index='5' name="-" />
</VoiceMeeterDeviceConfiguration>
<VoiceMeeterParameters>
<VoiceMeeterParameters>
<LabelStrip1>RØDE NT-USB+</LabelStrip1>
<LabelStrip2></LabelStrip2>
<LabelStrip3>Index HMD</LabelStrip3>
<LabelStrip4>Spotify</LabelStrip4>
<LabelStrip5>Firefox</LabelStrip5>
<LabelVirtualStrip1>System Audio</LabelVirtualStrip1>
<LabelVirtualStrip2>Game Audio</LabelVirtualStrip2>
<LabelVirtualStrip3>Voicechat</LabelVirtualStrip3>
{strip(1, EQon='1', busb='1', busb2='1')}
<StripComp index='1' gainin='0.00' attack='10.0' release='119.9' knee='0.40' comprate='2.469'
  threshold='-21.89' gainout='5.37' />
<StripGate index='1' thresin='-40.07' damping='-60.00' attack='7.0' hold='200.0' release='131.1' />
<StripPitch index='1' pitchon='1' drywet='0.00' pitchvalue='0.00' />
<Strip index='1' denoiser_g='3.00' dn_bypass='0' />
{strip(2)}
{strip(3)}
{strip(4, EQon='1', busa='1')}
{strip(5, busa='1')}
<StripComp index='5' gainin='3.02' comprate='1.000' threshold='-40.00' gainout='0.00' />
{strip(6, busa='1', busa2='1', dblevel='-6.50')}
<Strip index='6' EQGain1='3.00' EQGain2='0.00' EQGain3='-2.00' />
{strip(7, busa='1', busa2='1', mono='1')}
{strip(8, busa='1', busa2='1')}
<Bus index='1' mute='0' mono='0' EQon='0' dblevel='-30.00' />
<Bus index='2' mute='1' mono='0' EQon='1' monitor='1' dblevel='-9.00' />
<Bus index='3' mute='1' EQon='0' dblevel='0.00' />
<Bus index='4' mute='1' EQon='0' dblevel='0.00' />
<Bus index='5' mute='1' EQon='0' dblevel='0.00' />
<Bus index='6' mute='0' EQon='0' dblevel='0.00' />
<Bus index='7' mute='0' EQon='0' dblevel='0.00' />
<Bus index='8' mute='1' EQon='0' dblevel='0.00' />
<LabelBus1>Headset</LabelBus1>
<LabelBus2>Index HMD</LabelBus2>
<LabelBus3></LabelBus3>
<LabelBus4></LabelBus4>
<LabelBus5></LabelBus5>
<LabelVirtualBus1>Main Mic Output</LabelVirtualBus1>
<LabelVirtualBus2>Secondary Mic Output</LabelVirtualBus2>
<LabelVirtualBus3></LabelVirtualBus3>
<VoiceMeeterBUSEQ>
{cells("Bus", 2, [(12.5, 68.7, 2.5, 0), (-8.5, 653.57, 11.8, 0), (0, 8000, 3, 4)])}
</VoiceMeeterBUSEQ>
<VoiceMeeterBUSEQMem index='2' abmem='0' abselected='0' >
{cells("Bus", 2, [(99, 99, 1, 0)])}
</VoiceMeeterBUSEQMem>
<VoiceMeeterStripEQ>
{cells("Strip", 1, [(-6, 80, 1.5, 0), (0, 150, 1, 0), (-3.5, 400, 1.5, 0), (2, 3000, 1, 0)])}
{cells("Strip", 4, [(7, 66.74, 2.5, 5), (18, 231.07, 0.3, 0)])}
</VoiceMeeterStripEQ>
<VoiceMeeterStripEQMem index='1' abmem='0' abselected='0' >
{cells("Strip", 1, [(12, 1000, 1, 0)])}
</VoiceMeeterStripEQMem>
</VoiceMeeterParameters>
<VBANConfiguration>
<VBANStreamIn index='1' in='3' status='0' name='Stream1' ip='' port='6980' NQ='1' />
</VBANConfiguration>
</VBAudioVoicemeeterSettings>
"""

SOURCES = [
    ("alsa_input.usb-RODE_Microphones_RODE_NT-USB_-00.mono-fallback", "RØDE NT-USB+ Mono"),
    ("alsa_input.usb-Valve_Corporation_Valve_VR_Radio___HMD_Mic-01.mono-fallback", "Valve VR Radio & HMD Mic Mono"),
    ("alsa_input.pci-0000_00_1f.3.analog-stereo", "Built-in Audio Analog Stereo"),
]
SINKS = [
    ("alsa_output.usb-Razer_Razer_Kraken_V3_HyperSense-00.analog-stereo", "Razer Kraken V3 HyperSense Analog Stereo"),
    ("alsa_output.pci-0000_01_00.1.hdmi-stereo", "GA102 High Definition Audio Controller Digital Stereo (HDMI)"),
]


@pytest.fixture
def result(tmp_path):
    path = tmp_path / "voicemeeter.xml"
    path.write_text(POTATO, "utf-8")
    return import_voicemeeter(path, SOURCES, SINKS)


def test_hardware_inputs_and_devices(result):
    hw1, hw2, hw3 = (result.cfg["inputs"][k] for k in ("HW1", "HW2", "HW3"))
    assert hw1["name"] == "RØDE NT-USB+"
    assert hw1["device"] == SOURCES[0][0]
    assert hw1["routes"] == ["B1", "B2"]
    assert hw2["name"] == "Index HMD"
    assert hw2["device"] == SOURCES[1][0]
    assert hw3["name"] == ""


def test_microphone_effects(result):
    chain = result.cfg["inputs"]["HW1"]["effects"]
    assert [fx["type"] for fx in chain] == ["noise_reduction", "gate", "compressor"]
    comp = chain[2]["params"]
    assert comp["threshold"] == pytest.approx(-21.89)
    assert comp["ratio"] == pytest.approx(2.469)
    assert comp["makeup"] == pytest.approx(5.37)
    assert chain[1]["params"]["range"] == 60


def test_eq_uses_active_section_and_channel_one(result):
    eq = result.cfg["inputs"]["HW1"]["eq"]
    assert eq["enabled"] is True
    assert [(b["freq"], b["gain"]) for b in eq["bands"]] == [(80, -6), (150, 0), (400, -3.5), (3000, 2)]
    spotify_eq = result.cfg["inputs"]["V4"]["eq"]
    assert spotify_eq["bands"][0]["type"] == "lowshelf"
    bus_eq = result.cfg["buses"]["A2"]["eq"]
    assert bus_eq["enabled"] is True
    assert [b["type"] for b in bus_eq["bands"]] == ["peak", "peak", "highpass"]


def test_virtual_inputs_and_apps(result):
    inputs = result.cfg["inputs"]
    assert [inputs[k]["name"] for k in ("V1", "V2", "V3", "V4", "V5")] == [
        "System Audio", "Game Audio", "Voicechat", "Spotify", "Firefox"]
    assert inputs["V4"]["apps"] == ["spotify"]
    assert inputs["V5"]["apps"] == ["firefox"]
    assert inputs["V1"]["apps"] == []
    assert inputs["V1"]["routes"] == ["A1", "A2"]
    assert inputs["V1"]["gain_db"] == -6.5
    assert [b["gain"] for b in inputs["V1"]["eq"]["bands"]] == [3, 0, -2]
    assert inputs["V2"]["effects"][0]["params"]["mono"] is True
    assert inputs["V5"]["effects"][0] == {"type": "gain", "enabled": True, "params": {"gain": 3.02}}


def test_buses(result):
    buses = result.cfg["buses"]
    assert buses["A1"]["name"] == "Headset"
    assert buses["A1"]["gain_db"] == -30
    assert buses["A1"]["device"] == SINKS[0][0]
    assert buses["A2"]["mute"] is True
    assert buses["A2"]["device"] == ""
    assert buses["B1"]["name"] == "Main Mic Output"
    assert buses["B3"]["mute"] is True
    assert result.unmatched == ["Index HMD (NVIDIA High Definition Audio)"]


def test_match_device_handles_truncated_windows_names():
    assert match_device("Headset (Razer Kraken V3 HyperS", SINKS) == SINKS[0][0]
    assert match_device("Lautsprecher (Realtek High Definition Audio)", SINKS) is None


def test_rejects_other_files(tmp_path):
    path = tmp_path / "x.xml"
    path.write_text("<something/>")
    with pytest.raises(VoicemeeterError):
        import_voicemeeter(path)


def test_unused_channels_are_hidden(result):
    enabled = {k: ch["enabled"] for group in ("inputs", "buses") for k, ch in result.cfg[group].items()}
    assert [k for k, on in enabled.items() if not on] == ["HW3", "A3", "A4", "A5", "B3"]


def test_monitor_bus_is_taken_over(result):
    assert result.cfg["monitor"]["bus"] == "A2"
