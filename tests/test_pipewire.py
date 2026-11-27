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
