"""Locate and run ffmpeg / ffprobe, and measure loudness."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

# Searched after PATH, because background jobs often have a short PATH.
# Intel Homebrew: /usr/local/bin. Apple silicon Homebrew: /opt/homebrew/bin.
EXTRA_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")


class ToolError(RuntimeError):
    """ffmpeg is missing or a command failed."""


def find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for directory in (*EXTRA_DIRS, str(Path.home() / ".local" / "bin")):
        candidate = Path(directory) / name
        if candidate.exists():
            return str(candidate)
    raise ToolError(f"'{name}' was not found. See AGENTS.md, section 'Install ffmpeg'.")


def run_ffmpeg(args: list[str]) -> str:
    """Run ffmpeg and return its stderr (where the loudness summary is printed).

    Safety: ffmpeg runs with -y (overwrite), so refuse to write anywhere but a folder named "out",
    and never onto a file that is also an input. The original recording cannot be overwritten.
    """
    output = args[-1]
    if output != "-":  # "-" with -f null writes nothing
        inputs = {Path(args[i + 1]).resolve() for i, a in enumerate(args[:-1]) if a == "-i"}
        target = Path(output).resolve()
        if target in inputs or target.parent.name != "out":
            raise ToolError(f"refusing to write {output}: output must be inside an 'out' folder and must not be an input")
    result = subprocess.run(
        [find_tool("ffmpeg"), "-hide_banner", "-nostats", "-y", *args],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise ToolError(result.stderr[-3000:])
    return result.stderr


def duration(path: Path) -> float:
    result = subprocess.run(
        [find_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(result.stdout)
    except ValueError:
        raise ToolError(f"cannot read the duration of {path}: {result.stderr.strip()[-300:] or 'not an audio/video file?'}") from None


def has_encoder(name: str) -> bool:
    result = subprocess.run([find_tool("ffmpeg"), "-hide_banner", "-encoders"], capture_output=True, text=True)
    return re.search(rf"\s{re.escape(name)}\s", result.stdout) is not None


def summary_of(log: str) -> dict:
    """Parse the 'Summary:' block printed by ffmpeg's ebur128 filter."""
    if "Summary:" not in log:
        raise ToolError("no loudness summary in ffmpeg's output (does the file have an audio stream?)")
    block = log[log.rindex("Summary:"):]
    pick = lambda pattern: float(re.search(pattern, block).group(1))  # noqa: E731
    return {
        "lufs": pick(r"I:\s+(-?[\d.]+) LUFS"),
        "lra": pick(r"LRA:\s+(-?[\d.]+) LU"),
        "true_peak": pick(r"Peak:\s+(-?[\d.]+) dBFS"),
    }


def measure(path: Path) -> dict:
    """Integrated loudness (LUFS), loudness range (LU) and true peak (dBFS) of a file's audio."""
    log = run_ffmpeg(["-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    return summary_of(log)
