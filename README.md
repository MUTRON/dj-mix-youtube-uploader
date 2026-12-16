# dj-mix-youtube-uploader

Give an AI agent your raw DJ mix recording. It trims and levels the audio for YouTube, builds the video,
writes the title / description / tags from your templates, and uploads it to YouTube as a **private** video.
You check it and press "Publish" yourself.

```
raw recording -> trim + loudness (-14 LUFS, true peak <= -1 dB) -> mp3 + 16:9 video -> title / description / tags -> private upload
```

## Who made this, and why

Hi, I'm **MUTRON**. I started DJing around 1997 and making tracks in 2000. My debut EP came out on Zombie Nation's
Dekathlon Records, I run my own label CODONA, and I've played in Berlin, Paris and Geneva. These days I play rave,
techno, breakbeat and UK bass, and I'm a resident at Tokyo Decadance. More on my [profile](https://mutron.org/en/profile-en).

I record my sets, and for years the recording was the easy part. Turning a raw recording into something I'd be happy to
post took me over an hour by my own recollection (I never timed it): trimming the start and end, getting the level right
without clipping, making a video, writing the description, uploading. So the mixes sat on my disk.
I built this with an AI agent, one annoying step at a time, until I could hand the agent a recording
and get a private YouTube upload back. This repository is that workflow, cleaned up so it can be yours too.

If you use it, **send me your mix!** I'd love to hear it. (Yes, this is a shameless plug. Find me on my [profile](https://mutron.org/en/profile-en).)

## What it does

| Step | Command | Result |
|---|---|---|
| Level the audio | `python3 -m djmix build <mix folder>` | `out/*.mp3` and a JSON report. The result is **measured**, and gain and limiter are corrected until the target is met |
| Texts + video | `python3 -m djmix package <mix folder>` | title, description, tags, and a 1280x720 video with a still image; the video's audio is measured too |
| Upload | `python3 -m djmix upload <mix folder>` | checks the rules, refuses duplicates, uploads as private, re-reads the privacy status |
| All three | `python3 -m djmix run <mix folder>` | add `--dry-run` to do every check without uploading |

Why `-14 LUFS`: YouTube turns louder audio down to roughly that level and does not turn quiet audio up. YouTube does not
publish the number; it is widely observed by mastering engineers. Change `target_lufs` if you want something louder.
`loudnorm` is not used: when the true-peak limit is reached it falls back to changing gain over time. Gain plus a
true-peak limiter, measured afterwards, avoids that.

## Use it with an AI agent (recommended)

Works with an agent that can run commands on your computer (for example Claude Code, Codex, or similar).
A chat-only AI cannot process audio files.

1. Put this repository on your computer: `git clone <this repository>`.
2. Start your agent in that folder and paste:

   > Read AGENTS.md in this repository and set it up for me. Ask me the settings you need, one question at a time.

3. The agent installs what is missing (it asks first), asks about your channel naming and description, and writes `config.toml`.
4. You do the one-time Google sign-in (see `docs/youtube-api-setup.md`).
5. For each mix: make a folder with `mix.toml` (see `examples/mix.example.toml`) and your recording, then ask the agent to run it.

## Without an agent

```
python3 -m pip install -r requirements.txt     # Python 3.11+, ffmpeg on PATH
cp config.example.toml config.toml             # edit it
python3 -m djmix auth                          # once
python3 -m djmix run my-mix --dry-run
```

## Support

| Platform | Status |
|---|---|
| macOS (Intel and Apple silicon) | **Works.** This is the author's environment |
| Linux, Windows | Written to work (no macOS-only calls without a fallback), **not tested and not guaranteed** |

## Maintenance

This is a personal tool, shared as is. Fork it and change it freely (MIT).
**I do not review or answer pull requests, and I provide little to no support.**
**Security reports are welcome:** see [SECURITY.md](SECURITY.md).

## Safety

- The original recording is never modified. Everything is written to `out/` inside the mix folder.
- Uploads are always private. There is no option to change that.
- **The Google permission this tool holds cannot delete or change videos on your YouTube channel.** It asks for only
  two permissions: upload, and read-only access (used to check for a same-title video and to confirm the privacy
  status). So even a bug or a misbehaving agent cannot remove or rewrite what is already on your channel through
  this sign-in. This is about your YouTube account only: files on your computer are a separate matter, and an agent
  with shell access could still edit them. That is why the original recording is protected by an explicit rule
  (see `AGENTS.md`). To delete a test upload, use YouTube Studio yourself.
- Your Google credentials stay outside the repository (`~/.config/djmix/`).
- Run the tests: `python3 -m unittest discover -s tests -t .` (needs ffmpeg).

### How your Google sign-in is stored

- When you sign in (`python3 -m djmix auth`), Google shows its own consent page in your browser. **Your password never
  passes through this tool**, and you never paste a key or token into a chat.
- The result is written by the tool's own code (`djmix/youtube.py`) to a single file, `~/.config/djmix/token.json`,
  in plain JSON. The file is created readable and writable by you only (mode `600`), inside a folder only you can open (`700`).
- Nothing is sent anywhere except to Google's own API (to check for a same-title video, upload, and read back the
  privacy status). There is no other server, no analytics, and no telemetry. You can check this: the code is short
  and the only network libraries are Google's official client libraries.
- The two secret files (`client_secrets.json`, `token.json`) and your `config.toml` live outside the repository and
  are listed in `.gitignore`, so they cannot be committed by accident.
- To revoke access at any time: delete `token.json`, and remove the app at https://myaccount.google.com/permissions.
