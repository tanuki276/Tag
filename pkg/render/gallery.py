"""Build a portable, offline playlist for a collection of MP4s."""

import base64
import json
import subprocess
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe

from pkg.engine.modes import MODES
from pkg.render.director import Director
from pkg.render.hud import EVENTS, TACTICS


def _still(video, when, width):
    jpeg = subprocess.check_output(
        [
            get_ffmpeg_exe(),
            "-v",
            "error",
            "-ss",
            str(when),
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:-2",
            "-c:v",
            "mjpeg",
            "-q:v",
            "3",
            "-f",
            "image2pipe",
            "pipe:1",
        ]
    )
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def entry(replay, video, fps, camera):
    """Use a real match frame as the thumbnail; link to the action, not the result."""
    director = Director(replay, fps, camera)
    mode = MODES[replay.mode]
    highlights = []
    for shot in director.shots:
        when = (director.intro + (shot.turn - 4) * director.step_frames) / fps
        title = (
            "壁で視線を切る"
            if shot.kind == "cover"
            else EVENTS.get(shot.kind) or TACTICS[shot.kind]
        )
        highlights.append([when, title])
    if not highlights:
        highlights.append([director.intro / fps, "試合開始"])
    return {
        "title": mode.title,
        "objective": mode.objective,
        "seed": replay.seed,
        "file": Path(video).name,
        "duration": round(director.length / fps),
        "thumb": _still(video, (director.intro + 1) / fps, 256),
        "poster": _still(video, 0.75, 960),
        "highlights": highlights,
    }


def save_gallery(entries, directory):
    template = Path(__file__).with_name("gallery.html").read_text(encoding="utf-8")
    data = json.dumps(entries, ensure_ascii=False).replace("<", r"\u003c")
    path = Path(directory) / "koromaru.html"
    path.write_text(template.replace("/* MATCHES */", data), encoding="utf-8")
    return path
