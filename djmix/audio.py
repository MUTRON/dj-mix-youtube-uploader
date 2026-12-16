"""Raw recording -> trimmed, loudness-matched mp3.

Pipeline: trim -> (optional EQ / light compressor) -> gain -> true-peak limiter (4x oversampled) -> fades -> mp3.
The result is measured, and gain / limiter ceiling are corrected and re-rendered until the loudness is within
tolerance and the true peak is under the limit. `loudnorm` is deliberately not used: when the true-peak limit
is reached it falls back to changing gain over time.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import ffmpeg

CLICK_GUARD = 0.005  # seconds; a fade of 0 is a cut, with a 5 ms fade to avoid clicks
TOLERANCE = 0.2      # LU
MAX_TRIES = 8
COMPRESSOR = "acompressor=threshold=0.126:ratio=2:attack=20:release=250:knee=4:detection=rms"


def seconds(text) -> float:
    """'1:13:00' / '3:25' / '90' -> seconds."""
    total = 0.0
    for part in str(text).strip().split(":"):
        total = total * 60 + float(part)
    return total


def audio_filter(mix: dict, gain_db: float, ceiling_db: float) -> str:
    """The filter chain applied to the raw recording (the video uses the same chain)."""
    start, end = seconds(mix["start"]), seconds(mix["end"])
    length = end - start
    fade_in = max(float(mix.get("fade_in", 0)), CLICK_GUARD)
    fade_out = max(float(mix.get("fade_out", 0)), CLICK_GUARD)
    parts = [f"atrim=start={start}:end={end}", "asetpts=PTS-STARTPTS"]
    if mix.get("eq"):
        parts.append(mix["eq"])  # any ffmpeg filter chain, applied uniformly to the whole recording
    parts.append("aresample=176400")
    if mix.get("compressor"):
        parts.append(COMPRESSOR)
    parts += [
        f"volume={gain_db:.3f}dB",
        f"alimiter=limit={10 ** (ceiling_db / 20):.6f}:attack=5:release=80:level=false:latency=true",
        "aresample=44100",
        f"afade=t=in:st=0:d={fade_in}",
        f"afade=t=out:st={length - fade_out:.3f}:d={fade_out}",
    ]
    return ",".join(parts)


def build(folder: Path, mix: dict, settings: dict) -> dict:
    """Render the mp3 into <folder>/out and write a JSON report. Returns the report."""
    source = folder / mix["source"]
    start, end = seconds(mix["start"]), seconds(mix["end"])
    total = ffmpeg.duration(source)
    if not 0 <= start < end <= total:
        raise ValueError(f"start/end are outside the recording (start {start}s, end {end}s, recording {total:.1f}s)")
    length = end - start
    if float(mix.get("fade_in", 0)) + float(mix.get("fade_out", 0)) > length:
        raise ValueError("fade_in + fade_out is longer than the mix")

    target = float(mix["target_lufs"])
    tp_max = float(mix["true_peak"])
    out = folder / "out"
    out.mkdir(exist_ok=True)
    name = f"{folder.resolve().name}_{target:g}LUFS"
    mp3 = out / f"{name}.mp3"

    log = ffmpeg.run_ffmpeg(["-i", str(source), "-map", "0:a", "-af",
                             f"atrim=start={start}:end={end},ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    before = ffmpeg.summary_of(log)
    print(f"before: {before['lufs']} LUFS, true peak {before['true_peak']} dB")

    gain, ceiling = round(target - before["lufs"], 3), round(tp_max - 0.3, 3)
    attempts = []  # (penalty, gain, ceiling, result): the values that were actually rendered
    ok = False

    def render(gain, ceiling):
        ffmpeg.run_ffmpeg(["-i", str(source), "-map", "0:a", "-af", audio_filter(mix, gain, ceiling),
                           "-c:a", "libmp3lame", "-b:a", settings["audio"]["mp3_bitrate"], "-ar", "44100", str(mp3)])
        return ffmpeg.measure(mp3)

    for attempt in range(1, MAX_TRIES + 1):
        result = render(gain, ceiling)
        print(f"try {attempt}: gain {gain:+.2f} dB, ceiling {ceiling:.2f} dB -> "
              f"{result['lufs']} LUFS, true peak {result['true_peak']} dB")
        loud_ok = abs(result["lufs"] - target) <= TOLERANCE
        peak_ok = result["true_peak"] <= tp_max
        penalty = abs(result["lufs"] - target) + 3 * max(0.0, result["true_peak"] - tp_max)
        attempts.append((penalty, gain, ceiling, result))
        if loud_ok and peak_ok:
            ok = True
            break
        next_gain, next_ceiling = gain, ceiling
        if not peak_ok:
            next_ceiling -= result["true_peak"] - tp_max + 0.1
        if not loud_ok:
            next_gain += (target - result["lufs"]) * 1.2
        gain, ceiling = round(next_gain, 3), round(next_ceiling, 3)
    if not ok:
        _, gain, ceiling, result = min(attempts, key=lambda a: a[0])  # the closest attempt, rendered again below
        print("WARNING: could not reach the target within tolerance. Keeping the closest attempt.")
        result = render(gain, ceiling)

    report = {
        "source": mix["source"], "start": mix["start"], "end": mix["end"], "length_sec": round(length, 3),
        "target_lufs": target, "true_peak_max": tp_max, "gain_db": gain, "ceiling_db": ceiling,
        "before": before, "after_mp3": result, "ok": ok, "audio_filter": audio_filter(mix, gain, ceiling),
    }
    (out / f"{name}_audio.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"done: {mp3} ({ffmpeg.duration(mp3):.1f}s, within target: {ok})")
    return report


def report_path(folder: Path, mix: dict, settings: dict) -> Path:
    target = float(mix["target_lufs"])
    return folder / "out" / f"{folder.resolve().name}_{target:g}LUFS_audio.json"


def load_report(folder: Path, mix: dict, settings: dict) -> dict:
    path = report_path(folder, mix, settings)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run `build` first.")
    return json.loads(path.read_text(encoding="utf-8"))

