"""Vertical (1080x1920) short videos from the finished mp3: the cover image plus a moving waveform, no text.

Each short is a cut of the processed mp3 (`out/<folder name>.mp3`, made by `build`), so the times you give
are the times in that mp3 (and in the YouTube video). Shorts are never uploaded by this command.
"""
from __future__ import annotations

from pathlib import Path

from . import audio, ffmpeg, video

MAX_SECONDS = 180  # YouTube Shorts limit
FADE_IN, FADE_OUT = 0.5, 1.5

# Five looks. Positions of looks 3-5 are tuned for a cover with the main subject in the middle and a logo at
# the bottom. For another layout, look at a still frame first (`--types 1` is the safest).
TYPES = {1: "whole cover + big waveform", 2: "close-up crop + band at the bottom", 3: "whole cover + bars",
         4: "whole cover + thin line", 5: "whole cover + side bars"}


def parse_ranges(texts: list[str], total: float) -> list[tuple[float, float, str]]:
    out = []
    for text in texts:
        try:
            a, b = text.split("-")
            start, end = audio.seconds(a), audio.seconds(b)
        except ValueError:
            raise ValueError(f"range must look like 23:11-23:51, got: {text}") from None
        if not 0 <= start < end <= total or end - start > MAX_SECONDS:
            raise ValueError(f"range is outside the audio, or longer than {MAX_SECONDS}s: {text}")
        out.append((start, end - start, text))
    return out


def build_graph(kind: int, color: str, length: float, gain_db: float, zoom_crop: str | None) -> str:
    """ffmpeg filter graph. Input 0 = audio, input 1 = the cover image."""
    mono = "[a2]aformat=channel_layouts=mono,"
    full = ("[1:v]scale=1080:1350:force_original_aspect_ratio=decrease,pad=1080:1350:(ow-iw)/2:(oh-ih)/2:black[img];"
            f"color=c=black:s=1080x1920:r=30:d={length}[bg];[bg][img]overlay=0:285[b1]")
    out = "scale=out_range=tv,format=yuv420p[v]"
    wave = "scale=sqrt:draw=full"
    freq = f"fscale=log:win_size=2048:averaging=2:colors={color}:rate=30"
    if kind == 1:
        picture = (f"{mono}showwaves=s=1080x1200:mode=cline:rate=30:colors={color}:{wave},format=rgba,colorchannelmixer=aa=0.8[w];"
                   f"{full};[b1][w]overlay=0:360:format=auto:shortest=1,{out}")
    elif kind == 2:
        if not zoom_crop:
            raise ValueError('look 2 needs "zoom_crop" in mix.toml: "width:height:x:y" of the part of the cover to enlarge')
        picture = (f"{mono}showwaves=s=1080x360:mode=cline:rate=30:colors={color}:{wave},format=rgba,colorchannelmixer=aa=0.8[w];"
                   f"[1:v]crop={zoom_crop.replace(' ', '')},scale=1080:1920:flags=lanczos[bg];"
                   f"[bg][w]overlay=0:1360:format=auto:shortest=1,{out}")
    elif kind == 3:
        picture = (f"{mono}showfreqs=s=36x640:mode=bar:ascale=sqrt:{freq},scale=1080:640:flags=neighbor,format=rgb24,"
                   "drawgrid=w=30:h=700:t=4:color=black,colorkey=black:0.05:0,format=rgba,colorchannelmixer=aa=0.8[w];"
                   f"{full};[b1][w]overlay=0:500:format=auto:shortest=1,{out}")
    elif kind == 4:
        picture = (f"{mono}showwaves=s=360x120:mode=p2p:rate=30:colors={color}:{wave},scale=1080:360:flags=bilinear,"
                   "format=rgba,colorkey=black:0.15:0.1[w];"
                   f"{full};[b1][w]overlay=0:780:format=auto:shortest=1,{out}")
    else:  # 5: bars on the left and right. `volume` only sizes the picture; it does not change the output sound
        picture = (f"{mono}volume=14dB,showfreqs=s=30x340:mode=bar:ascale=cbrt:{freq},scale=1320:340:flags=neighbor,format=rgb24,"
                   "drawgrid=w=44:h=400:t=9:color=black,transpose=1,colorkey=black:0.05:0,format=rgba,colorchannelmixer=aa=0.8,"
                   f"split[l][r0];[r0]hflip[r];{full};[b1][l]overlay=0:300:format=auto:shortest=1[b2];"
                   f"[b2][r]overlay=740:300:format=auto:shortest=1,{out}")
    sound = ("[a1]aformat=channel_layouts=stereo,"
             f"volume={gain_db}dB,afade=t=in:d={FADE_IN},afade=t=out:st={length - FADE_OUT}:d={FADE_OUT}[a]")
    # Fix stereo before asplit; otherwise the mono setting of the waveform branch also turns the real output mono.
    return f"[0:a]aformat=channel_layouts=stereo,asplit=2[a1][a2];{picture};{sound}"


def side_level(inputs: list[str]) -> float:
    """Loudness (dB) of the left-minus-right difference. A mono signal gives a very low value."""
    log = ffmpeg.run_ffmpeg([*inputs, "-map", "0:a", "-af",
                             "pan=mono|c0=0.5*c0-0.5*c1,astats=measure_perchannel=none:measure_overall=RMS_level",
                             "-f", "null", "-"])
    return float(log.rsplit("RMS level dB:", 1)[1].split()[0])


def build(folder: Path, mix: dict, settings: dict, ranges: list[str], kinds: list[int],
          color: str | None = None, gain_db: float = 0.0) -> list[Path]:
    if any(k not in TYPES for k in kinds):
        raise ValueError("--types must be numbers from 1 to 5")
    if "image" not in mix:
        raise ValueError("mix.toml needs 'image' (the cover used in the shorts)")
    color = color or mix.get("short_color") or settings.get("shorts", {}).get("color", "0xffffff")
    mp3 = folder / "out" / f"{folder.resolve().name}.mp3"
    if not mp3.exists():
        raise FileNotFoundError(f"{mp3} not found. Run `build` first (the times are the times in this mp3).")
    plan = []
    for number, (start, length, text) in enumerate(parse_ranges(ranges, ffmpeg.duration(mp3)), 1):
        kind = kinds[(number - 1) % len(kinds)]
        path = folder / "out" / f"short_{number}_{text.replace(':', '')}_look{kind}.mp4"
        if path.exists():
            raise ValueError(f"stopped: {path.name} already exists (move or delete it first)")
        plan.append((start, length, path, kind))
    done = []
    for start, length, path, kind in plan:
        graph = build_graph(kind, color, length, gain_db, mix.get("zoom_crop"))
        ffmpeg.run_ffmpeg([
            "-ss", f"{start}", "-t", f"{length}", "-i", str(mp3),
            "-loop", "1", "-framerate", "30", "-t", f"{length}", "-i", str(folder / mix["image"]),
            "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", video.audio_encoder(), "-b:a", "320k", "-ar", "44100", "-ac", "2", "-movflags", "+faststart",
            "-t", f"{length}", str(path)])
        sound = ffmpeg.measure(path)
        peak_limit = float(mix["true_peak"])
        note = f" (OVER the true-peak limit {peak_limit} dB: lower it with --gain-db)" if sound["true_peak"] > peak_limit else ""
        side_short = side_level(["-i", str(path)])
        side_source = side_level(["-ss", f"{start}", "-t", f"{length}", "-i", str(mp3)])
        if side_short < side_source - 6:
            raise ValueError(f"stopped: stereo was lost in {path.name} (side level {side_short} dB, source {side_source} dB)")
        print(f"{path.name}: {ffmpeg.duration(path):.1f}s, {sound['lufs']} LUFS, true peak {sound['true_peak']} dB{note}")
        done.append(path)
    return done
