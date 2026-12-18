# Instructions for AI agents

You are setting up and running dj-mix-youtube-uploader for a person who may not know programming.
Explain things in plain words. Ask before installing anything or changing files outside this folder.

**Ask once, at the very start, in plain words** (in the person's language, no jargon, no file names), instead of several
technical confirmations. Say what will run, why, and that uploads are private. For example:

> I'm going to run this tool's program (it is public on GitHub) here, and put the few parts it needs in this workspace.
> It evens out your recording's volume and uploads it to YouTube as **private**. OK to go ahead?

(If you are on the person's own computer, say "in this folder" instead of "here", and name nothing outside it.)

## Rules that always apply

- **Never modify or delete the person's original recording.** All output goes to `out/` in the mix folder.
- **Uploads are private.** Do not try to change the privacy status, and do not publish for them.
- **Never delete or edit videos on YouTube, and never ask for more Google permissions.** The tool deliberately holds only the
  `youtube.upload` and `youtube.readonly` scopes, so it cannot delete. Do not add scopes (for example `youtube` or
  `youtube.force-ssl`), do not write code that calls delete/update, and do not work around a 403 "insufficient scopes"
  error. Tell the person to delete test uploads in YouTube Studio.
- **Sign-in is the tool's job, not yours.** The tool itself saves `token.json` (mode 600). Do not ask the person to paste
  a token, key or password into the chat, and do not read or write those files yourself.
- **Never print, copy or commit** `client_secrets.json`, `token.json`, or `config.toml`.
- Tell the person what you are about to do before each step that installs software or opens a browser.
- If the target loudness cannot be reached, report the closest result and why. Do not force it.

## 1. Check tools (ask before installing)

- Python 3.11 or newer: `python3 --version`.
- ffmpeg and ffprobe: `ffmpeg -version`.
  - macOS: `brew install ffmpeg` works on most machines. **If it fails** (for example, no prebuilt package is available
    and building from source fails), download a static build from https://evermeet.cx/ffmpeg/ or https://ffmpeg.org/download.html
    and put `ffmpeg` and `ffprobe` in `~/.local/bin` (tell the person where).
  - Check what `brew install` would do first: it can upgrade existing packages.
  - Linux: the distribution's `ffmpeg` package. Windows: https://ffmpeg.org/download.html (untested).
- Python packages: `python3 -m pip install -r requirements.txt` (use a virtual environment if pip refuses system-wide installs).
  If pip refuses to install system-wide, create a virtual environment in this folder (`python3 -m venv .venv`, then
  `.venv/bin/python -m pip install -r requirements.txt`) and **run every later command as `.venv/bin/python -m djmix ...`**
  instead of `python3 -m djmix ...`.
  They are needed **only for Google sign-in and upload**. `build` and `package` work without them, so for a trial without
  signing in you can skip this step.

## 2. Ask the person (one question at a time) and write `config.toml`

Start from `config.example.toml`. The person may know nothing about YouTube or audio: use plain words, say *why* you ask,
and offer a default. **Never suggest the repository author's links, profile or name** (this repository's README is about its
author, not about the person you are helping). If the person says to use their own accounts and you know them from your own
context (not from this README), confirm which one with them and use it. Ask:

1. "Should the title and description be English only?" (`channel.ascii_only`) Ask this first: if the title start below is
   not English, English-only does not fit.
2. "What should every video title start with?" (`channel.title_prefix`, e.g. their DJ name + "DJ Mix")
3. "Do you want links at the bottom of every description (your website, social media, mailing list)? Tell me the
   addresses, or say no." (`description.footer`; empty is fine)
4. **Only if they have a tracklist file** (ask "Do you have a tracklist for this mix, as a text file?"): "Should it show
   times? I can write 00:00 for every track, and you fix them by ear after the upload." (`description.timestamps`:
   `zero` or `none`). If they have no tracklist, skip this question: the description simply has no tracklist section.
5. Do not ask about loudness. Say: "I'll set the volume to -14 LUFS, the level that is generally considered best for
   YouTube. Tell me if you want a different value." (`audio.target_lufs`, default -14)

Write the answers to `config.toml` in this folder. Show it to the person.

## 3. Google sign-in (the person does this)

Open `docs/youtube-api-setup.md` and guide them through it step by step. The consent screen needs their click.

- **On the person's own computer (a browser is available):** `python3 -m djmix auth`.
- **In a sandbox or cloud machine without a browser:** use the two-step sign-in in the same document:
  `python3 -m djmix auth --manual` prints an address; the person opens it on their phone or computer, presses Allow, and
  pastes back the address the browser ended on (the "cannot be reached" page is expected); then
  `python3 -m djmix auth --code "<pasted address>"`. That pasted address holds a one-time code, not a token; it is the only
  thing they paste into the chat. Never ask for `client_secrets.json` contents or a token in text.
- **Give the sign-in address as a bare URL on a line of its own**, not as a labelled link: a person on a phone must be able to
  copy it. The address they paste back may start with `localhost:1/` (a phone drops the `http://`): the tool accepts that.
- Behind a proxy (typical in cloud sandboxes) the tool switches to a proxy-friendly transport by itself; nothing to do.
- Tell the person that in a cloud sandbox the sign-in is stored in that sandbox, and how to remove access afterwards
  (https://myaccount.google.com/permissions).

## 4. First test

Ask for a short audio file (a few minutes is enough) and a cover image. Create a mix folder from `examples/mix.example.toml`
(only `source` and `image` are really needed; see the comments in that file).

- **`build` needs only the recording.** Run it first, even before the event details are known:
  `python3 -m djmix build <folder>`. Report the printed before/after loudness numbers.
- **Check the cover image.** If it is not 16:9, tell the person and ask: keep the whole image with black bars
  (`image_fit = "pad"`, the default), or fill the frame and cut the edges (`"crop"`).
- **Event details** (`event`, `date`, `venue`, `district`, `city`, `genre`, `genre_intro`, `event_url`): ask for each one.
  The date goes into the title (`2026-08-29` form): ask for it. If the person does not know it, leave it empty and the title simply omits it.
  **Never guess them**: a wrong guess ends up in a public description. If the person tells you to use the cover image or
  flyer, you may read what is **printed** on it (name, date, venue; a clearly legible logo counts) but do not invent anything
  that is not printed. Say what you read (for example "I read the venue as DecaBar from the logo") and let them correct it. If the person does
  not know one, leave it empty (`""`). Empty parts are left out of the title and description (a line is dropped only when all its fields are empty); show the
  result and tell them what was left out.
  `genre_intro` is a short phrase that continues "A mix from <event> - ", for example `a techno set`.
- **Tracklist later:** if they have none yet, skip it. When they have one, add `tracklist = "tracklist.txt"` to `mix.toml`
  and run `package` again; the timestamps setting does not need to change.
- **Without signing in:** `python3 -m djmix package <folder>`. Show the title and description.
- **After signing in (section 3):** `python3 -m djmix upload <folder> --dry-run` (the recording and video are already made
  by `build` and `package`, so nothing is rebuilt). It checks everything except the upload itself, but it does contact
  Google (a same-title check), so it needs section 3 first. Only after the person agrees, run
  `python3 -m djmix upload <folder>` without `--dry-run`.

## 5. Every later mix

Ask for the recording, start and end times, fades, cover image, tracklist, event details. Write `mix.toml`.
Run `build` and `package`, then `python3 -m djmix upload <folder> --dry-run`, show the title and description, and run
`upload` (without `--dry-run`) only after the person agrees. (`run` does all three in one go but rebuilds the video each time.)
After uploading, remind them: the video is private; they check it and publish in YouTube Studio.

## 6. Shorts (optional)

Only if the person asks for vertical shorts. Needs the finished mp3 from `build` and `image` in `mix.toml`.
Ask which parts to cut (times in the finished mp3, at most 180 s each) and the waveform colour, then run
`python3 -m djmix shorts <folder> --ranges 23:11-23:51 --types 1` (see `docs/shorts.md`). Look 2 needs `zoom_crop` in `mix.toml`.
If a short reports a true peak over the limit, rerun with `--gain-db -1.3` (move the old file first; existing files are never overwritten).
Shorts are never uploaded by this tool: the person uploads them, as private, and checks them first.
