"""Original synthesized mallets, bass, percussion and event cues. No audio files needed."""

import wave

import numpy as np

from pkg.engine.modes import MODES

RATE = 44100


def soundtrack(director, path):
    duration = director.length / director.fps
    output = np.zeros((round(RATE * duration), 2), dtype=np.float32)
    mode = list(MODES).index(director.replay.mode)

    def tone(when, midi, length, level, *, pan=0, slide=0, decay=4.5, bell=0.15):
        start = round(when * RATE)
        samples = min(round(length * RATE), len(output) - start)
        if samples <= 0:
            return
        t = np.arange(samples) / RATE
        freq = 440 * 2 ** ((midi - 69) / 12)
        phase = 2 * np.pi * freq * (t + slide * t * t / (2 * length))
        envelope = np.minimum(1, t * 190) * np.exp(-decay * t / length)
        envelope *= np.clip((length - t) * 80, 0, 1)
        note = (
            level
            * envelope
            * (np.sin(phase) + bell * np.sin(phase * 2.004) + 0.08 * np.sin(3 * phase))
        )
        output[start : start + samples, 0] += note * (1 - pan)
        output[start : start + samples, 1] += note * (1 + pan)

    # Four bars per phrase. Offbeat plucks and alternating responses leave
    # room for the events, which land at the actual video clock's turn edges.
    key = [0, 5, 2, 7, 3, 0, 5, 7, 2, 4, 6, 1][mode]
    chords = [(48, 52, 55, 59), (45, 48, 52, 55), (41, 45, 48, 52), (43, 47, 50, 55)]
    step = 0.25
    beat = director.intro / director.fps
    finish = director.ending / director.fps
    for i, note in enumerate((60, 64, 67, 72, 76, 79)):
        tone(0.075 + i * 0.122, note + key, 0.78, 0.116, pan=i * 0.10 - 0.25, bell=0.33)
    for i in range(int((finish - beat) / step)):
        now = beat + i * step
        chord = chords[(i // 8) % 4]
        if i % 4 == 0:
            tone(now, key + chord[0] - 12, 0.475, 0.112, bell=0.37)
            tone(now, 42, 0.112, 0.105, slide=-0.65)
        if i % 4 == 2:
            for j in range(1, 4):
                tone(now, key + chord[j], 0.32, 0.039, pan=(j - 2) * 0.25)
            tone(now, 68, 0.055, 0.048, slide=-0.7, bell=0.45)
        if i % 8 in {0, 3, 5, 6} and (i // 8) % 4 != 3:
            j = (i * 3 + mode + i // 16) % 4
            tone(now + 0.018, chord[j] + key + 12, 0.41, 0.061, pan=0.19 * (-1) ** j, bell=0.30)
        if i % 2:
            tone(now, 87, 0.034, 0.01, slide=-0.54, bell=0.42)

    for frame in director.replay.frames[1:]:
        when = (director.intro + frame.result.turn * director.step_frames) / director.fps
        for event in frame.result.events[:2]:
            if event.kind in {"cover", "sneak", "snow_miss"}:
                continue
            pan = (event.pos[1] / len(director.replay.grid) - 0.5) * 0.8
            if event.kind in {
                "tag",
                "freeze",
                "defend",
                "found",
                "convert",
                "decoy",
                "splash",
                "spotted",
            }:
                tone(when, 79, 0.21, 0.135, pan=pan, slide=-0.76)
                tone(when + 0.08, 65, 0.28, 0.102, pan=pan, slide=-0.52)
            else:
                notes = (
                    (79, 83, 86, 91)
                    if event.kind in {"score", "rescue", "unlock", "escape"}
                    else (76, 83)
                )
                for i, note in enumerate(notes):
                    tone(when + 0.068 * i, note, 0.29, 0.098, pan=pan, bell=0.35)
    for i, note in enumerate((60, 64, 67, 72, 71, 74, 76, 79)):
        tone(finish + i * 0.13, key + note, 0.78, 0.136, pan=i * 0.08 - 0.28, bell=0.28)
    for note in (48, 55, 60, 64, 67, 72):
        tone(finish + 0.91, key + note, 1.21, 0.08, decay=3.5)
    # Small stereo room reflections, then smooth limiting and a short fade.
    echo = round(0.122 * RATE)
    output[echo:] += 0.15 * output[:-echo, ::-1]
    output[-RATE // 6 :] *= np.linspace(1, 0, RATE // 6)[:, None]
    pcm = (np.tanh(output * 1.36) * 30000).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(pcm.tobytes())
