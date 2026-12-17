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
| Shorts | `python3 -m djmix shorts <mix folder> --ranges 23:11-23:51` | vertical 1080x1920 videos (cover + waveform) cut from the finished mp3. Not uploaded. See [docs/shorts.md](docs/shorts.md) for the five looks |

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
| Linux (Ubuntu, Python 3.12.3, ffmpeg 8.1.2) | **Worked** in one trial (2026-12-16): `build` and `package` ran in the cloud sandbox of the AI agent Muse (app version 17.2, build 1140777282). Google sign-in was not tried there |
| Cloud AI agent, phone app (Muse) | **Worked end to end** (2026-12-17): sign-in with the two-step method, then a private upload, with the code exactly as published (the sandbox's proxy is handled by the tool). The saved sign-in was still there in a new conversation. The agent asked permission for each action (always / once / deny) and showed which site it wanted to reach |
| Claude Code on macOS | **Worked end to end** (2026-12-17): a 30-second test clip went through `build`, `package`, `upload --dry-run` and a real private upload, using a separate title prefix and the same sign-in as above |
| Windows | Written to work (no macOS-only calls without a fallback), **not tested and not guaranteed** |

**How long it takes** depends on your computer. In that cloud sandbox, a 30-second clip took about 43 seconds to turn into a video,
so budget roughly the length of the mix (or more) for a long one. On an ordinary laptop it is much faster.

## Maintenance

This is a personal tool, shared as is. Fork it and change it freely (MIT).
**I do not review or answer pull requests, and I provide little to no support.**
**Security reports are welcome:** see [SECURITY.md](SECURITY.md).

## Safety

### What the tool can and cannot do

| Question | Answer |
|---|---|
| Can it delete or change videos already on my YouTube channel? | **No.** The Google permission it holds is upload + read-only. Google itself rejects delete and edit requests. |
| Can it publish a video for me? | **No.** Uploads are always private. You publish in YouTube Studio after checking. |
| Can it upload the same mix twice by accident? | It stops if a video with the same title exists, and after one upload it writes `out/upload.json` and refuses to upload again. |
| Can it overwrite or delete my original recording? | **No.** Every file it writes goes into the `out/` folder of the mix folder, and it refuses to write onto any input file. It never deletes anything. |
| Can re-running replace my edits? | Generated audio and video are re-made each run (they can always be regenerated). Title, description and tags you edited by hand are kept as `*.bak` files before being replaced. |
| Where is my sign-in stored if I use a cloud AI agent? | In that agent's cloud machine, not on your computer. The token is limited as above (upload + read-only), and you can remove its access at any time at https://myaccount.google.com/permissions. |
| Can it read my password? | **No.** Sign-in happens on Google's own page in your browser. |
| Does it send data anywhere else? | **No.** The only network traffic is to Google's YouTube API. No analytics, no telemetry. |
| What is the worst case if the token leaks? | Someone could upload **private** videos to your channel. They could not delete, edit or publish anything. Revoke it at https://myaccount.google.com/permissions. |
| What about the AI agent I run it with? | The agent has its own powers on your computer (this tool cannot limit them). `AGENTS.md` tells it what not to do, but that is a request, not a lock. Read what the agent asks before you approve it. |

### Other notes

- To delete a test upload, use YouTube Studio yourself: the tool has no permission to do it.
- Your Google credentials stay outside the repository (`~/.config/djmix/`).
- Run the tests: `python3 -m unittest discover -s tests -t .` (needs ffmpeg).

### How your Google sign-in is stored

- When you sign in (`python3 -m djmix auth`), Google shows its own consent page in your browser. **Your password never
  passes through this tool**, and you never paste a key or token into a chat. (Signing in on a machine without a browser, for example an
  AI agent's cloud sandbox, has a two-step variant in which you paste back one address. It is not a token: it holds a one-time code that works once
  and expires within minutes, and is useless without a private file the first step wrote on that machine; see
  `docs/youtube-api-setup.md`.)
- The result is written by the tool's own code (`djmix/youtube.py`) to a single file, `~/.config/djmix/token.json`,
  in plain JSON. The file is created readable and writable by your user account only (mode `600`), inside a folder that other user accounts on the
  same computer cannot open (`700`). This does not hide it from programs running as *you* (including an AI agent with shell
  access). That is why the token is limited (see the table above) and why `AGENTS.md` forbids agents from reading it.
- Nothing is sent anywhere except to Google's own API (to check for a same-title video, upload, and read back the
  privacy status). There is no other server, no analytics, and no telemetry. You can check this: the code is short
  and the only network libraries are Google's official client libraries.
- The two secret files (`client_secrets.json`, `token.json`) and your `config.toml` live outside the repository and
  are listed in `.gitignore`, so they cannot be committed by accident.
- To revoke access at any time: delete `token.json`, and remove the app at https://myaccount.google.com/permissions.
