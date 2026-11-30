import hashlib
import io
import json

import pytest

from tuxmeeter import updater

PAYLOAD = b"\x7fELF" + b"x" * 1000


class FakeResponse(io.BytesIO):
    headers = {}


def release_json(version="9.9.9", payload=PAYLOAD, digest=True):
    asset = {"name": f"TuxMeeter-{version}-x86_64.AppImage", "browser_download_url": "https://example/app",
             "size": len(payload)}
    if digest:
        asset["digest"] = "sha256:" + hashlib.sha256(payload).hexdigest()
    return {"tag_name": f"v{version}", "body": "Notes", "html_url": "https://example/release",
            "assets": [{"name": "tuxmeeter-9.9.9.tar.gz"}, asset]}


@pytest.mark.parametrize(("a", "b", "newer"), [
    ("0.5.1", "0.5.0", True), ("0.10.0", "0.9.9", True), ("0.5.0", "0.5.0", False), ("0.4.9", "0.5.0", False),
    ("v1.0", "0.9.9", True),
])
def test_is_newer(a, b, newer):
    assert updater.is_newer(a, b) is newer


def test_latest_release_parses_the_appimage_asset():
    data = json.dumps(release_json()).encode()
    release = updater.latest_release(opener=lambda request: FakeResponse(data))
    assert release.version == "9.9.9"
    assert release.asset_name == "TuxMeeter-9.9.9-x86_64.AppImage"
    assert release.sha256 == hashlib.sha256(PAYLOAD).hexdigest()
    assert release.notes == "Notes"


def test_latest_release_wraps_network_errors():
    def broken(request):
        raise OSError("offline")

    with pytest.raises(updater.UpdateError):
        updater.latest_release(opener=broken)


def test_download_replaces_versioned_appimage(tmp_path):
    current = tmp_path / f"TuxMeeter-{updater.__version__}-x86_64.AppImage"
    current.write_bytes(b"old")
    release = updater.parse_release(release_json())
    seen = []
    path = updater.download(release, current, lambda d, t: seen.append((d, t)),
                            opener=lambda request: FakeResponse(PAYLOAD))
    assert path == tmp_path / "TuxMeeter-9.9.9-x86_64.AppImage"
    assert path.read_bytes() == PAYLOAD
    assert path.stat().st_mode & 0o111
    assert not current.exists()
    assert seen[-1] == (len(PAYLOAD), len(PAYLOAD))


def test_download_keeps_unversioned_name(tmp_path):
    current = tmp_path / "TuxMeeter.AppImage"
    current.write_bytes(b"old")
    release = updater.parse_release(release_json(digest=False))
    path = updater.download(release, current, opener=lambda request: FakeResponse(PAYLOAD))
    assert path == current
    assert current.read_bytes() == PAYLOAD


def test_download_rejects_wrong_checksum(tmp_path):
    current = tmp_path / "TuxMeeter.AppImage"
    current.write_bytes(b"old")
    release = updater.parse_release(release_json())
    release.sha256 = "0" * 64
    with pytest.raises(updater.UpdateError):
        updater.download(release, current, opener=lambda request: FakeResponse(PAYLOAD))
    assert current.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [current]


def test_download_can_be_cancelled(tmp_path):
    current = tmp_path / "TuxMeeter.AppImage"
    current.write_bytes(b"old")
    release = updater.parse_release(release_json())
    with pytest.raises(updater.Cancelled):
        updater.download(release, current, cancelled=lambda: True, opener=lambda request: FakeResponse(PAYLOAD))
    assert current.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [current]


def test_clean_environment_drops_the_old_mount():
    env = {"APPDIR": "/tmp/.mount_old", "APPIMAGE": "/x", "PATH": "/tmp/.mount_old/usr/bin:/usr/bin",
           "LD_LIBRARY_PATH": "/tmp/.mount_old/lib", "HOME": "/home/justin"}
    clean = updater.clean_environment(env)
    assert clean == {"PATH": "/usr/bin", "HOME": "/home/justin"}


@pytest.mark.parametrize(("message", "expected"), [
    (b"show\n", False), (b"show 99.0.0\n", True), (f"show {updater.__version__}\n".encode(), False),
    (b"show 0.0.1\n", False), (b"garbage", False),
])
def test_hand_over_only_to_newer_versions(message, expected):
    assert updater.hand_over(message) is expected
