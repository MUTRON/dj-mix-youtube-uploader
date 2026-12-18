# Shorts (vertical videos)

`python3 -m djmix shorts <mix folder> --ranges 23:11-23:51 27:02-27:47 --types 1,3`

Cuts parts of the finished mp3 (`out/<folder name>.mp3`, made by `build`) into 1080x1920 videos: the cover image
and a moving waveform, no text. The times are the times in that mp3, which are also the times in the YouTube video.
Nothing is uploaded. Upload shorts yourself, as private, and check them first.

| Option | Meaning |
|---|---|
| `--ranges` | parts to cut, `start-end`, at most 180 s each |
| `--types` | looks 1-5, assigned to the ranges in order and repeated (default `1`) |
| `--color` | waveform colour like `0xc266ff` (default: `[shorts] color` in `config.toml`, else white) |
| `--gain-db` | lower the volume when a short's true peak is over the limit, e.g. `-1.3` |

![The five looks, left to right: look 1 to look 5. Sample cover and sample audio made for this page.](images/shorts-looks.jpg)

Left to right: look 1 to look 5 (a made-up cover and a test tone, waveform colour `0xffe14d`).

Looks: 1 whole cover + big waveform, 2 close-up crop + band (needs `zoom_crop = "width:height:x:y"` in `mix.toml`),
3 bars, 4 thin line, 5 side bars. Looks 3-5 are placed for a cover with the subject in the middle and a logo at the
bottom; for another layout check a still frame first, or stay with look 1.

Each short fades in for 0.5 s and out for 1.5 s. After writing, the audio is measured (loudness, true peak) and the
command stops if stereo was lost. Output: `out/short_<n>_<start>-<end>_look<k>.mp4`; an existing file is never overwritten.
