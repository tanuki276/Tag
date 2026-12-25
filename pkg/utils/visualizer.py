"""Stream 3D frames directly to H.264. No asset downloads or stale PNG directories."""

import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from imageio_ffmpeg import get_ffmpeg_exe

from pkg.render.director import Director
from pkg.render.graphics import Graphics
from pkg.render.hud import Overlay
from pkg.render.scene import Stage
from pkg.render.sound import soundtrack


@contextmanager
def broadcast(replay, height=720, fps=24, camera="auto", samples=4):
    width = round(height * 16 / 9 / 2) * 2
    director = Director(replay, fps, camera)
    graphics = Graphics(width, height, samples=samples)
    try:
        stage = Stage(graphics, replay)
        overlay = Overlay(replay, width, height)

        def frame(index):
            moment = director.at(index)
            return overlay.apply(stage.render(moment), moment)

        yield director, frame, width
    finally:
        graphics.close()


def render_video(
    replay, output, *, height=720, fps=24, camera="auto", audio=True, samples=4, progress=None
):
    output = Path(output)
    output.parent.mkdir(exist_ok=True, parents=True)
    # Rename only after successful encoding, preserving any previous result on failure.
    with (
        TemporaryDirectory(dir=output.parent) as tmp,
        broadcast(replay, height, fps, camera, samples) as (director, frame, width),
    ):
        movie = Path(tmp) / "movie.mp4"
        command = [
            get_ffmpeg_exe(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{width}x{height}",
            "-framerate",
            str(fps),
            "-i",
            "pipe:0",
        ]
        if audio:
            music = Path(tmp) / "sound.wav"
            soundtrack(director, music)
            command += ["-i", str(music), "-c:a", "aac", "-b:a", "160k"]
        command += [
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(movie),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            try:
                for index in range(director.length):
                    encoder.stdin.write(frame(index).tobytes())
                    if progress and index % (fps * 5) == 0:
                        progress(index, director.length)
                encoder.stdin.close()
                if encoder.wait():
                    raise RuntimeError(f"FFmpeg failed with exit code {encoder.returncode}")
            except BaseException:
                encoder.kill()
                raise
        movie.replace(output)
        return director.length
