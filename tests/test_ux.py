import json

import pytest
from typer.testing import CliRunner

import win2sonos.__main__ as cli
from win2sonos import mute


def test_no_command_starts_tray(monkeypatch):
    called = []
    monkeypatch.setattr(cli, "tray", lambda: called.append(True))
    result = CliRunner().invoke(cli.app, [])
    assert result.exit_code == 0
    assert called == [True]


def test_version_does_not_start_tray(monkeypatch):
    monkeypatch.setattr(cli, "tray", lambda: pytest.fail("tray started"))
    result = CliRunner().invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert "win2sonos" in result.stdout


def test_main_prints_friendly_error_not_traceback(monkeypatch, capsys):
    def boom():
        raise RuntimeError("No speaker matches 'Kitchen'. Found: Office")

    monkeypatch.setattr(cli, "app", boom)
    monkeypatch.setattr(cli, "_launched_from_explorer", lambda: False)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "Error: No speaker matches 'Kitchen'" in err
    assert "Traceback" not in err


def test_main_explains_port_in_use(monkeypatch, capsys):
    def boom():
        raise OSError(10048, "error while attempting to bind on address ('0.0.0.0', 8901)")

    monkeypatch.setattr(cli, "app", boom)
    monkeypatch.setattr(cli, "_launched_from_explorer", lambda: False)
    with pytest.raises(SystemExit):
        cli.main()
    assert "already running" in capsys.readouterr().err


def test_recover_stale_restores_and_clears(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    state = tmp_path / "win2sonos" / "mute_state.json"
    state.parent.mkdir()
    state.write_text(json.dumps({"prev": False}), encoding="utf-8")

    restored = []

    class FakeMute:
        def __init__(self, prev):
            restored.append(prev)

        def restore(self):
            state.unlink()

    monkeypatch.setattr(mute, "SystemMute", FakeMute)
    assert mute.recover_stale() is True
    assert restored == [False]
    assert not state.exists()


def test_recover_stale_noop_without_state(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert mute.recover_stale() is False


def test_recover_stale_discards_corrupt_state(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    state = tmp_path / "win2sonos" / "mute_state.json"
    state.parent.mkdir()
    state.write_text("not json", encoding="utf-8")
    assert mute.recover_stale() is False
    assert not state.exists()


def test_first_start_hint_shown_once(tmp_path, monkeypatch):
    from win2sonos import config
    from win2sonos.tray import TrayApp

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    class FakeIcon:
        visible = False

        def __init__(self):
            self.notes = []

        def notify(self, message, title):
            self.notes.append(message)

    icon = FakeIcon()
    TrayApp()._on_ready(icon)
    assert icon.visible is True
    assert len(icon.notes) == 1 and "^" in icon.notes[0]
    assert config.load()["hint_shown"] is True

    again = FakeIcon()
    TrayApp()._on_ready(again)
    assert again.notes == []
