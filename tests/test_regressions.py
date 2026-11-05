import json
import threading

from win2sonos import config
from win2sonos.encoder import FEED_QUEUE_SIZE, Encoder


def test_encoder_stop_does_not_hang_with_full_queue():
    # Writer never started (simulates a dead writer): queue fills, stop() must still return.
    e = Encoder("ffmpeg-not-started")
    for _ in range(FEED_QUEUE_SIZE + 10):
        e.feed(b"x")
    assert e.feed_drops == 10

    t = threading.Thread(target=e.stop, daemon=True)
    t.start()
    t.join(timeout=2)
    assert not t.is_alive()


def test_config_load_merges_defaults_for_partial_file(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    p = tmp_path / "win2sonos" / "config.json"
    p.parent.mkdir()
    p.write_text(json.dumps({"last_device": "Office"}), encoding="utf-8")

    cfg = config.load()
    assert cfg["last_device"] == "Office"
    assert cfg["mute"] is True
    assert cfg["autostart"] is False


def test_config_load_rejects_non_dict(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    p = tmp_path / "win2sonos" / "config.json"
    p.parent.mkdir()
    p.write_text("[1, 2]", encoding="utf-8")

    assert config.load() == config.DEFAULTS
