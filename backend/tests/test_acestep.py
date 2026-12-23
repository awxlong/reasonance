import json
from pathlib import Path

import httpx
import pytest

from app.music.acestep import STYLES, AceStepMusic
from app.music.base import MusicError, SongRequest
from app.schemas import Genre

REQ = SongRequest(song_id="s1", lyrics="[Verse 1]\nPlants make food\n\n[Chorus]\nSun and leaf", genre=Genre.pop,
                  seconds=60, seed=1234)


def wrap(data, code=200, error=None):
    return httpx.Response(200, json={"data": data, "code": code, "error": error, "timestamp": 0, "extra": None})


class FakeAce:
    """Scripted ACE-Step server. `polls` is how many queued replies come before the result."""

    def __init__(self, polls=1, final_status=1, up=True):
        self.polls, self.final_status, self.up = polls, final_status, up
        self.released: dict | None = None
        self.queries = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if not self.up:
            raise httpx.ConnectError("refused")
        p = req.url.path
        if p == "/health":
            return wrap({"status": "ok"})
        if p == "/release_task":
            self.released = json.loads(req.content)
            return wrap({"task_id": "t-1", "status": "queued"})
        if p == "/query_result":
            assert json.loads(req.content) == {"task_id_list": ["t-1"]}
            self.queries += 1
            if self.queries <= self.polls:
                return wrap([{"task_id": "t-1", "status": 0, "result": "[]", "progress_text": "running"}])
            result = json.dumps([{"file": "/v1/audio?path=%2Ftmp%2Fx.mp3", "status": "1"}])
            return wrap([{"task_id": "t-1", "status": self.final_status, "result": result,
                          "progress_text": "out of memory" if self.final_status == 2 else ""}])
        if p == "/v1/audio":
            assert req.url.params["path"] == "/tmp/x.mp3"
            return httpx.Response(200, content=b"ID3fake-mp3")
        return httpx.Response(404)


def client(fake, **kw) -> AceStepMusic:
    return AceStepMusic("http://ace:8001", http=httpx.Client(transport=httpx.MockTransport(fake)),
                        sleep=lambda s: None, **kw)


def test_compose_submits_polls_and_saves_into_data_dir(tmp_path: Path):
    fake = FakeAce(polls=2)
    path = client(fake).compose(REQ, tmp_path / "audio")
    assert path == tmp_path / "audio" / "s1-1234.mp3" and path.read_bytes() == b"ID3fake-mp3"
    assert fake.queries == 3
    body = fake.released
    assert body["batch_size"] == 1 and body["use_format"] is False
    assert body["seed"] == 1234 and body["use_random_seed"] is False
    assert body["lyrics"] == REQ.lyrics and body["audio_duration"] == 60 and body["thinking"] is True
    assert body["prompt"] == STYLES[Genre.pop][0] and body["audio_format"] == "mp3"


def test_every_style_asks_for_a_clear_vocal():
    assert set(STYLES) == set(Genre)
    assert all("clear" in style and "vocal" in style for style, _ in STYLES.values())


def test_no_planner_lm_means_no_thinking():
    assert client(FakeAce(), lm_model="").payload(REQ)["thinking"] is False


def test_failed_task_gives_readable_error(tmp_path):
    with pytest.raises(MusicError, match="could not make the song: out of memory"):
        client(FakeAce(final_status=2)).compose(REQ, tmp_path)


def test_wrapped_error_code_is_reported(tmp_path):
    def handler(req):
        return wrap(None, code=500, error="model not loaded")
    with pytest.raises(MusicError, match="model not loaded"):
        client(handler).compose(REQ, tmp_path)


def test_server_down_unmanaged_says_how_to_start(tmp_path):
    c = client(FakeAce(up=False))
    with pytest.raises(MusicError, match="acestep-api"):
        c.compose(REQ, tmp_path)
    h = c.health()
    assert not h.ok and "acestep-api" in h.start_hint


def install(tmp_path: Path, lm="acestep-5Hz-lm-1.7B") -> Path:
    d = tmp_path / "ACE-Step-1.5"
    (d / "checkpoints" / "acestep-v15-turbo").mkdir(parents=True)
    (d / "checkpoints" / lm).mkdir()
    (d / "pyproject.toml").write_text("")
    return d


class FakeProc:
    def __init__(self, fake: FakeAce):
        self.fake, self.pid, self.returncode, self.stopped = fake, 99999999, None, False

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0
        return 0


def test_managed_starts_server_for_the_song_and_stops_it(tmp_path, monkeypatch):
    fake = FakeAce(up=False)
    procs: list[FakeProc] = []

    def popen(cmd, **kw):
        assert cmd[:3] == ["uv", "run", "acestep-api"] and "--lm-model-path" in cmd and kw["cwd"] == d
        assert kw["env"]["HF_HUB_OFFLINE"] == "1" and kw["start_new_session"]
        fake.up = True               # the server comes up after launch
        procs.append(FakeProc(fake))
        return procs[0]

    killed = []
    monkeypatch.setattr("app.music.acestep.os.killpg", lambda pid, sig: (killed.append(sig), setattr(fake, "up", False)))
    d = install(tmp_path)
    c = client(fake, managed=True, acestep_dir=d, popen=popen)
    assert c.health().detail == "starts automatically when a song is made"
    c.compose(REQ, tmp_path / "audio")
    assert len(procs) == 1 and killed and not fake.up
    assert "stopped afterwards" in c.last_note


def test_managed_stops_server_even_when_generation_fails(tmp_path, monkeypatch):
    fake = FakeAce(up=False, final_status=2)
    killed = []
    monkeypatch.setattr("app.music.acestep.os.killpg", lambda pid, sig: killed.append(sig))

    def popen(cmd, **kw):
        fake.up = True
        return FakeProc(fake)

    with pytest.raises(MusicError):
        client(fake, managed=True, acestep_dir=install(tmp_path), popen=popen).compose(REQ, tmp_path)
    assert killed


def test_managed_uses_an_already_running_server_and_leaves_it(tmp_path):
    def popen(*a, **k):
        raise AssertionError("must not start a second server")
    c = client(FakeAce(), managed=True, acestep_dir=install(tmp_path), popen=popen)
    c.compose(REQ, tmp_path)
    assert c.last_note == ""


def test_managed_reports_missing_install(tmp_path):
    c = client(FakeAce(up=False), managed=True, acestep_dir=tmp_path / "nowhere")
    h = c.health()
    assert not h.ok and "not installed" in h.detail
    with pytest.raises(MusicError, match="not installed"):
        c.compose(REQ, tmp_path)


def test_managed_server_that_dies_on_start(tmp_path):
    class Dead(FakeProc):
        def poll(self):
            return 1
    c = client(FakeAce(up=False), managed=True, acestep_dir=install(tmp_path), popen=lambda *a, **k: Dead(None),
               log_path=tmp_path / "ace.log")
    with pytest.raises(MusicError, match="stopped while starting"):
        c.compose(REQ, tmp_path)
