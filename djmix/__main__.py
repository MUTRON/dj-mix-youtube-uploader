"""Command line: python -m djmix {build,package,upload,run,shorts,auth} <mix folder>"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import audio, config, ffmpeg, shorts, texts, video, youtube


def load_tracks(folder: Path, mix: dict):
    if not mix.get("tracklist"):
        return None
    return texts.parse_tracklist(folder / mix["tracklist"])


def write_text_keeping_old(path, text):
    """Write a text file. If a different version exists (you may have edited it by hand), keep it as <name>.<time>.bak."""
    if path.exists() and path.read_text(encoding="utf-8") != text:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path.rename(path.with_name(f"{path.name}.{stamp}.bak"))
        print(f"kept your previous version: {path.name}.{stamp}.bak")
    path.write_text(text, encoding="utf-8")


def cmd_build(folder, mix, settings, _args):
    audio.build(folder, mix, settings)


def cmd_package(folder, mix, settings, args):
    title, description, tags = texts.build_texts(mix, settings, load_tracks(folder, mix))
    out = folder / "out"
    out.mkdir(exist_ok=True)
    name = folder.resolve().name
    write_text_keeping_old(out / f"{name}_title.txt", title)
    write_text_keeping_old(out / f"{name}_description.txt", description)
    write_text_keeping_old(out / f"{name}_tags.txt", ", ".join(tags))
    print(f"title: {title}\n\n{description}\ntags: {', '.join(tags)}\n")
    if not args.text_only:
        video.build(folder, mix, settings, audio.load_report(folder, mix, settings))


def cmd_upload(folder, mix, settings, args):
    name = folder.resolve().name
    out = folder / "out"
    if (out / "upload.json").exists():
        sys.exit(f"stopped: this mix was already uploaded ({out / 'upload.json'})")
    report = audio.load_report(folder, mix, settings)
    mp4 = out / f"{name}_{report['target_lufs']:g}LUFS_youtube.mp4"
    title = (out / f"{name}_title.txt").read_text(encoding="utf-8").strip()
    description = (out / f"{name}_description.txt").read_text(encoding="utf-8")
    tags = [t.strip() for t in (out / f"{name}_tags.txt").read_text(encoding="utf-8").split(",") if t.strip()]
    texts.check_rules(title, description, tags, settings)
    sound = ffmpeg.measure(mp4)
    if sound["true_peak"] > report["true_peak_max"] or abs(sound["lufs"] - report["target_lufs"]) > audio.TOLERANCE:
        sys.exit(f"stopped: the video's audio is outside the target {sound}")
    client = youtube.service(settings)
    same = youtube.find_same_title(client, title)
    if same:
        sys.exit(f"stopped: a video with the same title already exists ({same})")
    print(f"checks passed: {mp4.name}, audio {sound}\ntitle: {title}\nprivacy: {youtube.PRIVACY} (fixed)")
    if args.dry_run:
        return
    video_id = youtube.upload(client, mp4, title, description, tags)
    youtube.record(folder, video_id, mp4, title, description, tags, sound)
    item = client.videos().list(part="snippet,status", id=video_id).execute()["items"][0]
    actual = item["status"]["privacyStatus"]
    print(f"done: https://youtu.be/{video_id} (privacy now: {actual})")
    if actual != youtube.PRIVACY:
        sys.exit(f"WARNING: the video is not private ({actual}). Check YouTube Studio now.")


def cmd_run(folder, mix, settings, args):
    cmd_build(folder, mix, settings, args)
    cmd_package(folder, mix, settings, args)
    cmd_upload(folder, mix, settings, args)


def cmd_shorts(folder, mix, settings, args):
    if not args.ranges:
        sys.exit("error: give the parts to cut, e.g. --ranges 23:11-23:51 27:02-27:47 (times in the finished mp3)")
    kinds = [int(x) for x in args.types.split(",")]
    shorts.build(folder, mix, settings, args.ranges, kinds, args.color, args.gain_db)


def cmd_auth(_folder, _mix, settings, args):
    if args.manual:  # step 1: print the address to open on any device
        print("Open this address on any device, sign in and press Allow:\n")
        print(youtube.manual_start(settings))
        print("\nThe browser will then show a page that cannot be reached. That is expected.\n"
              "What you paste back is NOT a token: it holds a one-time code that works once and expires within minutes.\n"
              "Copy the whole address from the address bar (it starts with http://localhost:1/) and run:\n"
              '  python3 -m djmix auth --code "<that address>"')
        return
    if args.code:  # step 2
        youtube.manual_finish(settings, args.code)
        print("authorised. The token was saved.")
        return
    youtube.service(settings)
    print("authorised. The token was saved.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="djmix", description=__doc__)
    ap.add_argument("command", choices=["build", "package", "upload", "run", "shorts", "auth"])
    ap.add_argument("folder", nargs="?", type=Path, default=Path("."))
    ap.add_argument("--config", type=Path, help="config.toml (default: ./config.toml, then ~/.config/djmix/config.toml)")
    ap.add_argument("--dry-run", action="store_true", help="upload / run: do every check, but do not upload")
    ap.add_argument("--manual", action="store_true", help="auth: sign in without a browser on this machine (step 1: print the address)")
    ap.add_argument("--code", help="auth: step 2 of --manual; the address the browser ended on")
    ap.add_argument("--text-only", action="store_true", help="package: write the texts only, no video")
    ap.add_argument("--ranges", nargs="+", help="shorts: parts of the finished mp3, e.g. 23:11-23:51 (max 180 s each)")
    ap.add_argument("--types", default="1", help="shorts: looks 1-5, comma separated, assigned to the ranges in order (e.g. 1,3,4)")
    ap.add_argument("--color", help="shorts: waveform colour, e.g. 0xc266ff (default: [shorts] color in config.toml)")
    ap.add_argument("--gain-db", type=float, default=0.0, help="shorts: lower the volume if the true peak is over the limit (e.g. -1.3)")
    args = ap.parse_args(argv)
    settings = config.load_settings(args.config)
    try:
        if args.command == "auth":
            return cmd_auth(None, None, settings, args)
        folder = args.folder.resolve()
        mix = config.load_mix(folder, settings)
        {"build": cmd_build, "package": cmd_package, "upload": cmd_upload, "run": cmd_run, "shorts": cmd_shorts}[args.command](
            folder, mix, settings, args)
    except (ValueError, FileNotFoundError, ffmpeg.ToolError) as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
