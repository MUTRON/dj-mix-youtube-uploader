"""Title, description and tags from templates, with rule checks (also run again right before upload)."""
from __future__ import annotations

import csv
import io
import re
import string
from dataclasses import dataclass
from pathlib import Path

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
TITLE_COLS = ["Track Title", "Title", "\u66f2\u540d", "\u30c8\u30e9\u30c3\u30af\u30bf\u30a4\u30c8\u30eb"]  # English and Japanese rekordbox headers
ARTIST_COLS = ["Artist", "\u30a2\u30fc\u30c6\u30a3\u30b9\u30c8"]
MIX_COLS = ["Mix Name", "Remix"]


@dataclass
class Track:
    artist: str
    title: str
    mix: str = ""

    @property
    def label(self) -> str:
        base = f"{self.artist} - {self.title}" if self.artist else self.title
        text = f"{base} ({self.mix})" if self.mix else base
        # YouTube turns "#" in a description into a hashtag; "SMD #3A" would become one.
        return re.sub(r"\s+", " ", text.replace("#", "＃"))


def _decode(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16-le")
    if raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16-be")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-16-le")


def parse_tracklist(path: Path) -> list[Track]:
    """A rekordbox history export (tab-separated, with a header row) or a plain list ('Artist - Title' per line)."""
    text = _decode(path.read_bytes())
    first = text.splitlines()[0] if text.strip() else ""
    tracks: list[Track] = []
    if "\t" in first and any(col in first for col in TITLE_COLS):
        for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
            pick = lambda cols: next((row[c].strip() for c in cols if row.get(c)), "")  # noqa: E731
            title, artist = pick(TITLE_COLS), pick(ARTIST_COLS)
            if title or artist:
                tracks.append(Track(artist, title or "Unknown Title", pick(MIX_COLS)))
    else:
        for line in text.splitlines():
            line = line.strip()
            if line:
                artist, _, title = line.partition(" - ")
                tracks.append(Track(artist, title) if title else Track("", artist))
    if not tracks:
        raise ValueError(f"no tracks found in {path}")
    return tracks


def tracklist_text(tracks: list[Track], timestamps: str) -> str:
    lines = []
    for i, track in enumerate(tracks, 1):
        stamp = "00:00 " if timestamps == "zero" else ""
        lines.append(f"{i:02d}. {stamp}{track.label}")
    return "\n".join(lines)


def fields(mix: dict, settings: dict, tracks: list[Track] | None) -> dict:
    """Values available to templates."""
    date = str(mix.get("date", ""))
    values = {k: str(v) for k, v in mix.items() if isinstance(v, (str, int, float))}
    values["prefix"] = settings["channel"]["title_prefix"]
    values["city"] = str(mix.get("city", ""))
    values.update(year="", date_dotted="", date_long="")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        y, m, d = date.split("-")
        values.update(year=y, date_dotted=f"{y}.{m}.{d}", date_long=f"{MONTHS[int(m) - 1]} {int(d):02d}, {y}")
    values["tracklist"] = tracklist_text(tracks, settings["description"]["timestamps"]) if tracks else ""
    return values


class _Strict(dict):
    def __missing__(self, key):
        raise KeyError(key)


def render(template: str, values: dict) -> str:
    try:
        return string.Formatter().vformat(template, (), _Strict(values))
    except KeyError as e:
        raise ValueError(f"template uses {{{e.args[0]}}}, which is not set in mix.toml (or is not a known field)") from None


def tidy(line: str) -> str:
    """Remove the traces an empty field leaves in a line: empty brackets, a dangling " - ", "@", or ",".
    Example: "Show (2026.08.29) -  @ Venue, " -> "Show (2026.08.29) @ Venue"."""
    line = re.sub(r"\s*[\(\[][\s,.\-@:]*[\)\]]", "", line)       # empty ( ) or [ ]
    line = re.sub(r"\s+-\s+(?=[@,.])", " ", line)                  # " - @", " - ,", " - ."
    line = re.sub(r"\s*@\s*(?=[,.]|$)", "", line)                  # "@ ," or a trailing "@"
    line = re.sub(r"\s*,\s*(?=[,.])", "", line)                    # ", ," or ", ."
    line = re.sub(r"\s+(?=[.,])", "", line)                         # a space before "." or ","
    line = re.sub(r"[,\s]+$", "", line.rstrip())                    # trailing comma
    line = re.sub(r"\s+-$", "", line)                               # trailing " -"
    return re.sub(r"[ \t]{2,}", " ", line).strip()


def _names(line: str) -> list[str]:
    return [n for _, n, _, _ in string.Formatter().parse(line) if n]


def render_description(template: str, values: dict) -> str:
    """Render the description. A line whose placeholders are all empty is left out. A line with some empty
    placeholders keeps the known parts and is tidied (see `tidy`). A separator line left with nothing after it is removed."""
    lines = []
    for line in template.splitlines():
        names = _names(line)
        empty = [n for n in names if n in values and not str(values[n]).strip()]
        if names and len(empty) == len(names):
            continue
        text = render(line, values)
        lines.append(tidy(text) if empty else text)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")
    out = text.split("\n")
    while out and (not out[-1].strip() or set(out[-1].strip()) <= {"-"}):
        out.pop()
    return "\n".join(out)


def build_texts(mix: dict, settings: dict, tracks: list[Track] | None) -> tuple[str, str, list[str]]:
    if tracks and mix.get("drop_tracks"):
        drop = set(mix["drop_tracks"])  # 1-based track numbers to leave out of the description
        if any(not 1 <= n <= len(tracks) for n in drop):
            raise ValueError("drop_tracks has a number outside the tracklist")
        tracks = [t for i, t in enumerate(tracks, 1) if i not in drop]
    values = fields(mix, settings, tracks)
    try:
        title = tidy(render(settings["channel"]["title_template"], values))
    except ValueError as e:
        raise ValueError(f"{e}. The title needs it: set it in mix.toml (a date is written date = \"YYYY-MM-DD\"), "
                         "or change channel.title_template in config.toml (for example to \"{prefix}\").") from None
    description = render_description(settings["description"]["template"], values) + "\n"
    footer = settings["description"]["footer"].strip()
    if footer:
        description = (description + "\n" if description.strip() else "") + footer + "\n"
    tags = []
    for template in settings["tags"]["template"] + list(mix.get("extra_tags", [])):
        if any(n in values and not str(values[n]).strip() for n in _names(template)):
            continue  # a tag that needs a field left empty is skipped
        try:
            tag = render(template, values).strip()
        except ValueError:
            continue  # a tag that needs a field this mix does not have is skipped
        if tag and tag not in tags:
            tags.append(tag)
    check_rules(title, description, tags, settings)
    return title, description, tags


def check_rules(title: str, description: str, tags: list[str], settings: dict) -> None:
    """YouTube limits and the rules from config. Raises ValueError listing every violation."""
    errors = []
    prefix = settings["channel"]["title_prefix"]
    if not title.startswith(prefix):
        errors.append(f"title does not start with '{prefix}'")
    if len(title) > 100:
        errors.append("title is longer than 100 characters")
    if "#" in title:
        errors.append("title contains '#'")
    if len(re.findall(r"(?<!\S)#\w+", description)) > 3:
        errors.append("more than 3 hashtags in the description")
    if re.search(r"[<>]", title + description):
        errors.append("'<' and '>' are not allowed by YouTube")
    if len(description.encode("utf-8")) > 5000:
        errors.append("description is longer than 5000 bytes")
    if sum(len(t) + (2 if " " in t else 0) for t in tags) > 500:
        errors.append("tags are longer than 500 characters in total")
    if settings["channel"]["ascii_only"] and re.search(r"[^\x00-\x7f─-╿—–▶＃]", title + description):
        errors.append("non-ASCII characters found while ascii_only is on")
    if errors:
        raise ValueError("; ".join(errors))
