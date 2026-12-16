"""Settings (config.toml) and per-mix job files (mix.toml). Requires Python 3.11+ (tomllib)."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

if sys.version_info < (3, 11):  # pragma: no cover
    raise SystemExit("Python 3.11 or newer is required (tomllib). See AGENTS.md.")

import tomllib  # noqa: E402

DEFAULTS = {
    "channel": {
        "title_prefix": "DJ Mix",
        "title_template": "{prefix} ({date_dotted}) - {genre} @ {event}, {city}",
        "ascii_only": False,
    },
    "description": {
        "template": (
            "A mix from {event} - {genre_intro}.\n\n"
            "Recorded: {date_long} @ {venue}, {district}, {city}\n"
            "Event details: {event_url}\n\n"
            "----------------------\n\n"
            "{tracklist}\n"
        ),
        "footer": "",
        "timestamps": "zero",  # "zero": every track at 00:00 (fill in by ear after upload) | "none": names only
    },
    "tags": {
        "template": ["{prefix}", "{genre}", "{genre} mix", "{genre} DJ mix", "DJ mix {year}", "{event}", "{district}"],
    },
    "audio": {"target_lufs": -14.0, "true_peak": -1.0, "mp3_bitrate": "320k", "compressor": False},
    "youtube": {
        "client_secrets": "~/.config/djmix/client_secrets.json",
        "token": "~/.config/djmix/token.json",
    },
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_settings(path: Path | None) -> dict:
    """Defaults, overridden by config.toml. Search: --config, ./config.toml, ~/.config/djmix/config.toml."""
    candidates = [path] if path else [Path("config.toml"), Path("~/.config/djmix/config.toml").expanduser()]
    for candidate in candidates:
        if candidate and candidate.exists():
            with open(candidate, "rb") as f:
                return _merge(DEFAULTS, tomllib.load(f))
    if path:
        raise FileNotFoundError(f"config file not found: {path}")
    return copy.deepcopy(DEFAULTS)


def load_mix(folder: Path, settings: dict) -> dict:
    """<folder>/mix.toml. Required: source. Optional: start (default: beginning), end (default: end of the recording). Audio settings from config.toml fill in what mix.toml omits."""
    file = folder / "mix.toml"
    if not file.exists():
        raise FileNotFoundError(f"{file} not found (see examples/mix.example.toml)")
    with open(file, "rb") as f:
        mix = tomllib.load(f)
    if "source" not in mix:
        raise ValueError("mix.toml is missing 'source'")
    mix.setdefault("start", "0")  # optional: from the beginning of the recording
    if "end" not in mix:  # optional: to the end of the recording
        from . import ffmpeg
        mix["end"] = f"{ffmpeg.duration(folder / mix['source']):.3f}"
    for key in ("target_lufs", "true_peak", "compressor"):
        mix.setdefault(key, settings["audio"][key])
    return mix
