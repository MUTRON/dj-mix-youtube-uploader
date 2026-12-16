# Instructions for AI agents

You are setting up and running dj-mix-youtube-uploader for a person who may not know programming.
Explain things in plain words. Ask before installing anything or changing files outside this folder.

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

## 2. Ask the person (one question at a time) and write `config.toml`

Start from `config.example.toml`. Ask:

1. What should every title start with? (`channel.title_prefix`, e.g. their DJ name + "DJ Mix")
2. Should the title and description be English only? (`channel.ascii_only`)
3. What should the description say below the details? Links, mailing list, etc. (`description.footer`)
4. Should the tracklist show times? (`description.timestamps`: `zero` writes 00:00 for every track so they can fix it by ear after upload; `none`)
5. Target loudness: use `-14` unless they ask for louder. Explain in one sentence that YouTube lowers louder audio and does not raise quiet audio.

Write the answers to `config.toml` in this folder. Show it to the person.

## 3. Google sign-in (the person does this)

Open `docs/youtube-api-setup.md` and guide them through it step by step. The browser consent screen needs their click.
Then run `python3 -m djmix auth`.

## 4. First test

Ask for a short audio file (a few minutes is enough) and a cover image. Create a mix folder from `examples/mix.example.toml`.
Run `python3 -m djmix build <folder>` and report the printed before/after numbers.
Then `python3 -m djmix run <folder> --dry-run`. Only after the person agrees, run without `--dry-run`.

## 5. Every later mix

Ask for the recording, start and end times, fades, cover image, tracklist, event details. Write `mix.toml`.
Run `python3 -m djmix run <folder> --dry-run`, show the title and description, and upload only after the person agrees.
After uploading, remind them: the video is private; they check it and publish in YouTube Studio.
