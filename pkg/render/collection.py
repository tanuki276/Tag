"""Join same-format match broadcasts without recompressing the 3D frames."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from imageio_ffmpeg import get_ffmpeg_exe

from pkg.engine.modes import MODES
from pkg.render.sound import RATE


def compile_matches(matches, output, fps, audio=True):
    """Create a chaptered MP4 from (mode, video path, frame count) triples."""
    output = Path(output)
    output.parent.mkdir(exist_ok=True, parents=True)
    playlist = ["ffconcat version 1.0"]
    metadata = [";FFMETADATA1", "title=ころまるパーク"]
    offset = 0
    audio_inputs, filters, channels = [], [], []
    for index, (mode, path, length) in enumerate(matches):
        name = Path(path).resolve().as_posix()
        if "\n" in name or "\r" in name:
            raise ValueError("Video path cannot contain a newline")
        escaped = name.replace("'", "'\\''")
        playlist.extend([f"file '{escaped}'", f"duration {length / fps:.9f}"])
        metadata.extend(
            [
                "[CHAPTER]",
                f"TIMEBASE=1/{fps}",
                f"START={offset}",
                f"END={offset + length}",
                f"title={MODES[mode].title}",
            ]
        )
        if audio:
            # The final AAC packet can extend beyond the last frame. Decode each
            # stream separately to discard priming and trim at the sample boundary.
            audio_inputs.extend(["-i", name])
            count = round(RATE * (offset + length) / fps) - round(RATE * offset / fps)
            channel = f"[a{index}]"
            filters.append(
                f"[{index + 2}:a:0]apad,atrim=end_sample={count},asetpts=PTS-STARTPTS{channel}"
            )
            channels.append(channel)
        offset += length

    with TemporaryDirectory(dir=output.parent) as temp:
        directory = Path(temp)
        videos = directory / "videos.txt"
        chapters = directory / "chapters.txt"
        combined = directory / "combined.mp4"
        videos.write_text("\n".join(playlist) + "\n", encoding="utf-8")
        chapters.write_text("\n".join(metadata) + "\n", encoding="utf-8")
        command = [
            get_ffmpeg_exe(),
            "-v",
            "error",
            "-nostdin",
            "-copyts",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(videos),
            "-f",
            "ffmetadata",
            "-i",
            str(chapters),
            *audio_inputs,
            "-map",
            "0:v:0",
            "-c:v",
            "copy",
            "-map_metadata",
            "1",
            "-map_chapters",
            "1",
        ]
        if audio:
            filters.append("".join(channels) + f"concat=n={len(channels)}:v=0:a=1[mix]")
            command.extend(
                [
                    "-filter_complex",
                    ";".join(filters),
                    "-map",
                    "[mix]",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "160k",
                ]
            )
        subprocess.run([*command, "-movflags", "+faststart", str(combined)], check=True)
        combined.replace(output)
    return output
