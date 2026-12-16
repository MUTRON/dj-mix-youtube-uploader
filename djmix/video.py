"""A 16:9 YouTube video from one still image and the processed audio."""
from __future__ import annotations

from pathlib import Path

from . import audio, ffmpeg


def audio_encoder() -> str:
    """macOS AudioToolbox AAC (`aac_at`) when present; otherwise ffmpeg's built-in `aac`.

    The built-in encoder can push true peak up by about 1 dB, so the result is always measured afterwards.
    """
    return "aac_at" if ffmpeg.has_encoder("aac_at") else "aac"


def image_filter(mix: dict) -> str:
    """16:9 (1280x720). image_fit = "pad" (default): whole image with black bars; "crop": fill the frame, cut the edges."""
    fit = mix.get("image_fit", "pad")
    if fit == "crop":
        return "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,scale=out_range=tv,format=yuv420p"
    if fit == "pad":
        return ("scale=1280:720:force_original_aspect_ratio=decrease,"
                "pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black,scale=out_range=tv,format=yuv420p")
    raise ValueError('image_fit must be "pad" or "crop"')


def build(folder: Path, mix: dict, settings: dict, report: dict) -> Path:
    """Apply the same audio chain as `build` straight to the raw recording (no re-encoding of the mp3),
    then measure the video's audio. If the AAC encoder moved it out of range (the built-in `aac` can add
    about 1 dB of true peak), the gain and limiter ceiling are corrected and the video is encoded again.
    Raises if the target still cannot be met."""
    if "image" not in mix:
        raise ValueError("mix.toml needs 'image' (a still image for the video)")
    target, tp_max = report["target_lufs"], report["true_peak_max"]
    gain, ceiling = report["gain_db"], report["ceiling_db"]
    if audio.audio_filter(mix, gain, ceiling) != report["audio_filter"]:
        raise ValueError("mix.toml changed after `build`. Run `build` again.")
    video = folder / "out" / f"{folder.resolve().name}_{target:g}LUFS_youtube.mp4"
    for attempt in range(1, 5):
        ffmpeg.run_ffmpeg([
            "-loop", "1", "-i", str(folder / mix["image"]), "-i", str(folder / mix["source"]),
            "-map", "0:v", "-map", "1:a",
            "-vf", image_filter(mix),
            "-af", audio.audio_filter(mix, gain, ceiling),
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", audio_encoder(), "-b:a", "320k", "-movflags", "+faststart",
            "-t", f"{report['length_sec']}", str(video),
        ])
        sound = ffmpeg.measure(video)
        print(f"video try {attempt}: {video.name} ({ffmpeg.duration(video):.1f}s), audio {sound}")
        loud_ok = abs(sound["lufs"] - target) <= audio.TOLERANCE
        peak_ok = sound["true_peak"] <= tp_max
        if loud_ok and peak_ok:
            return video
        if not peak_ok:
            ceiling = round(ceiling - (sound["true_peak"] - tp_max + 0.1), 3)
        if not loud_ok:
            gain = round(gain + (target - sound["lufs"]), 3)
    raise ValueError(f"the video's audio is outside the target ({sound}). Do not upload this video.")
