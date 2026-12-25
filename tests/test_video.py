"""Check replay timing without a GPU. CI also decodes a real headless H.264 broadcast."""

import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest
from imageio_ffmpeg import read_frames

from pkg.engine.modes import MODES
from pkg.render.director import Director
from pkg.render.hud import Overlay
from pkg.render.scene import travel
from pkg.render.sound import RATE, soundtrack
from pkg.replay import simulate


def test_dashes_round_actual_corner_without_shortcuts():
    path = [(1, 1), (1, 2), (2, 2)]
    assert travel(path, 0.5)[0] == (1, 2)
    for fraction in np.linspace(0, 1, 41):
        (y, x), _, _ = travel(path, fraction)
        assert x == 2 or y == 1
    assert travel([path[0]], 0.73)[0] == path[0]


def test_director_cuts_only_to_actions_and_wide_option_never_cuts():
    r = simulate("tag", 42)
    auto, wide = Director(r, 24), Director(r, 24, "wide")
    assert auto.shots and not wide.shots
    assert auto.at(0).section == "intro"
    assert auto.at(auto.length - 1).section == "result"
    for shot in auto.shots:
        step = r.frames[shot.turn].result
        assert shot.kind in {e.kind for e in step.events} | {
            a.metadata["mode"] for a in step.intents.values()
        }
        idx = auto.intro + shot.turn * auto.step_frames
        assert auto.at(idx).shot == shot and wide.at(idx).shot is None
    assert [auto.at(auto.intro + i * auto.step_frames).turn for i in range(r.turns + 1)] == list(
        range(r.turns + 1)
    )


def test_synthesized_soundtrack_matches_frame_clock_and_has_headroom(tmp_path):
    director = Director(simulate("freeze_tag", 54, turns=15), 12)
    soundtrack(director, tmp_path / "music.wav")
    with wave.open(str(tmp_path / "music.wav")) as audio:
        assert audio.getnchannels() == 2 and audio.getframerate() == RATE
        assert audio.getnframes() == round(RATE * director.length / director.fps)
        pcm = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
        assert 5000 < np.abs(pcm).max() < 32767


@pytest.mark.parametrize("mode", MODES)
def test_all_titles_and_results_render_at_low_resolution(mode):
    from PIL import Image

    r = simulate(mode, 42, turns=3)
    director = Director(r)
    overlay = Overlay(r, 640, 360)
    for idx in [0, director.intro, director.length - 1]:
        image = overlay.apply(Image.new("RGB", (640, 360)), director.at(idx))
        assert image.getbbox() is not None and image.size == (640, 360)


def test_cli_lists_all_games_and_supports_headless_runs(tmp_path):
    root = Path(__file__).resolve().parents[1]
    command = [sys.executable, str(root / "main.py")]
    result = subprocess.run(
        [*command, "--list-modes"], cwd=tmp_path, capture_output=True, check=True, text=True
    )
    for name, mode in MODES.items():
        assert name in result.stdout and mode.title in result.stdout
    subprocess.run(
        [*command, "--mode", "all", "--no-video", "--replay", "--turns", "4"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
    )
    assert {p.stem for p in (tmp_path / "results").glob("*.json")} == set(MODES)
    assert not list(tmp_path.rglob("*.mp4"))


@pytest.mark.skipif(
    os.environ.get("TAG_TEST_VIDEO") != "1", reason="Enable for an EGL/GL 3.3 machine"
)
def test_mp4_decodes_and_has_distinct_game_and_result(tmp_path):
    from pkg.utils.visualizer import render_video

    path = tmp_path / "test.mp4"
    r = simulate("tag", seed=42, turns=3)
    count = render_video(r, path, height=360, fps=12, samples=0)
    reader = read_frames(str(path))
    meta = next(reader)
    assert meta["codec"] == "h264" and meta["size"] == (640, 360) and meta["fps"] == 12
    assert meta.get("audio_codec") == "aac"
    seen = 0
    for idx, frame in enumerate(reader):
        if idx == 0:
            first = frame
        if idx == 27:
            game = frame
        seen += 1
    assert seen == count and len({first, game, frame}) == 3
    assert np.frombuffer(game, dtype=np.uint8).std() > 25
    assert list(tmp_path.iterdir()) == [path]

    from imageio_ffmpeg import get_ffmpeg_exe

    from pkg.render.collection import compile_matches
    from pkg.render.gallery import entry, save_gallery

    game = entry(r, path, 12, "wide")
    assert game["file"] == "test.mp4" and game["duration"] == round(count / 12)
    assert game["thumb"].startswith("data:image/jpeg;base64,")
    assert game["poster"] != game["thumb"]
    assert game["highlights"] == [[Director(r, 12).intro / 12, "試合開始"]]
    game["file"] = "</script>.mp4"
    html = save_gallery([game], tmp_path).read_text(encoding="utf-8")
    assert "</script>.mp4" not in html and "鬼ごっこ" in html
    assert "/* MATCHES */" not in html

    folder = tmp_path / "動画's"
    movie = compile_matches([("tag", path, count), ("maze", path, count)], folder / "all.mp4", 12)
    metadata = subprocess.check_output(
        [
            get_ffmpeg_exe(),
            "-v",
            "error",
            "-i",
            str(movie),
            "-f",
            "ffmetadata",
            "pipe:1",
        ]
    ).decode("utf-8")
    assert metadata.count("[CHAPTER]") == 2
    assert "鬼ごっこ" in metadata and "迷路レース" in metadata
    reader = read_frames(str(movie))
    meta = next(reader)
    assert meta["audio_codec"] == "aac"
    assert sum(1 for _ in reader) == 2 * count


def test_cli_reuses_saved_moves_and_exports_balance_without_video(tmp_path, capsys, monkeypatch):
    import json

    from pkg import cli
    from pkg.replay import Replay

    record = tmp_path / "replay.json"
    cli.main(["--mode", "snowball", "--seed", "81", "--no-video", "--output", str(record)])
    expected = Replay.load(record)
    assert expected.mode == "snowball"
    assert expected.seed == 81
    capsys.readouterr()
    stats = tmp_path / "balance.json"
    cli.main(["--mode", "tag", "--seed", "1", "--trials", "2", "--output", str(stats)])
    assert json.loads(capsys.readouterr().out) == json.loads(stats.read_text())
    assert sum(json.loads(stats.read_text())[0]["wins"].values()) == 2

    def fail_if_simulating(*args, **kwargs):
        pytest.fail("Replay import must not simulate the match again")

    monkeypatch.setattr(cli, "simulate", fail_if_simulating)
    cli.main(["--from-replay", str(record), "--no-video"])
    output = capsys.readouterr().out
    assert "雪合戦" in output and "seed=81" in output
    assert expected.report == json.loads(output.splitlines()[1])
    assert not list(tmp_path.glob("*.mp4"))


@pytest.mark.parametrize(
    "args",
    [
        ["--mode", "all", "--output", "all.mp4"],
        ["--seed", "0", "--from-replay", "game.json"],
        ["--turns", "0"],
        ["--mode", "maze", "--compilation"],
        ["--mode", "all", "--no-video", "--compilation"],
        ["--trials", "1", "--output", "game.mp4"],
    ],
)
def test_cli_rejects_incompatible_inputs(args):
    from pkg.cli import arguments

    with pytest.raises(SystemExit) as error:
        arguments(args)
    assert error.value.code == 2
