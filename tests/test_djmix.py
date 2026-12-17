import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from djmix import audio, config, ffmpeg, shorts, texts, video

# Built-in defaults only: never read the real ~/.config/djmix/config.toml.
SETTINGS = copy.deepcopy(config.DEFAULTS)


class TextTests(unittest.TestCase):
    MIX = {"event": "Test Night", "date": "2026-08-14", "venue": "Club X", "district": "Downtown",
           "city": "Berlin", "event_url": "https://example.com/e", "genre": "Techno", "genre_intro": "a long techno set"}

    def test_build_texts(self):
        tracks = [texts.Track("A", "One"), texts.Track("B", "Two #3A", "Remix")]
        title, description, tags = texts.build_texts(self.MIX, SETTINGS, tracks)
        self.assertEqual(title, "DJ Mix (2026.08.14) - Techno @ Test Night, Berlin")
        self.assertIn("01. 00:00 A - One", description)
        self.assertIn("＃3A", description)  # '#' replaced, so YouTube does not make a hashtag
        self.assertIn("Techno mix", tags)

    def test_drop_tracks(self):
        tracks = [texts.Track("A", "One"), texts.Track("B", "Two")]
        _, description, _ = texts.build_texts({**self.MIX, "drop_tracks": [1]}, SETTINGS, tracks)
        self.assertNotIn("A - One", description)
        self.assertIn("01. 00:00 B - Two", description)
        with self.assertRaises(ValueError):
            texts.build_texts({**self.MIX, "drop_tracks": [5]}, SETTINGS, tracks)

    def test_missing_field_is_an_error(self):
        mix = dict(self.MIX)
        del mix["venue"]
        with self.assertRaises(ValueError):
            texts.build_texts(mix, SETTINGS, None)

    def test_rules(self):
        with self.assertRaises(ValueError):
            texts.check_rules("Other title", "x", [], SETTINGS)
        with self.assertRaises(ValueError):
            texts.check_rules("DJ Mix #1", "x", [], SETTINGS)
        with self.assertRaises(ValueError):
            texts.check_rules("DJ Mix", "#a #b #c #d", [], SETTINGS)

    def test_japanese_rekordbox_headers(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "h.txt"
            p.write_text("#\t\u30c8\u30e9\u30c3\u30af\u30bf\u30a4\u30c8\u30eb\t\u30a2\u30fc\u30c6\u30a3\u30b9\u30c8\n1\tSong\tBand\n", encoding="utf-8")
            self.assertEqual([t.label for t in texts.parse_tracklist(p)], ["Band - Song"])

    def test_plain_tracklist(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.txt"
            p.write_text("A - One\nB - Two\n", encoding="utf-8")
            self.assertEqual([t.label for t in texts.parse_tracklist(p)], ["A - One", "B - Two"])

    def test_seconds(self):
        self.assertEqual(audio.seconds("1:13:00"), 4380)
        self.assertEqual(audio.seconds("3:25"), 205)


class ShortsTests(unittest.TestCase):
    def test_parse_ranges(self):
        self.assertEqual(shorts.parse_ranges(["0:10-0:40"], 100), [(10.0, 30.0, "0:10-0:40")])
        with self.assertRaises(ValueError):
            shorts.parse_ranges(["0:10-0:05"], 100)      # ends before it starts
        with self.assertRaises(ValueError):
            shorts.parse_ranges(["0:10-3:20"], 1000)     # longer than 180 s
        with self.assertRaises(ValueError):
            shorts.parse_ranges(["0:10-2:00"], 60)       # past the end of the audio

    def test_look_2_needs_zoom_crop(self):
        with self.assertRaises(ValueError):
            shorts.build_graph(2, "0xffffff", 30, 0.0, None)
        for kind in (1, 3, 4, 5):
            self.assertIn("[v]", shorts.build_graph(kind, "0xffffff", 30, 0.0, None))


def _have_ffmpeg():
    try:
        ffmpeg.find_tool("ffmpeg")
        return True
    except ffmpeg.ToolError:
        return False


@unittest.skipUnless(_have_ffmpeg(), "ffmpeg is not installed")
class PipelineTests(unittest.TestCase):
    def test_build_and_video_reach_target(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "mix1"
            (folder / "in").mkdir(parents=True)
            # 40 s of quiet noise with a tone: a stand-in for a quiet raw recording
            subprocess.run([ffmpeg.find_tool("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i",
                            "sine=frequency=220:duration=40,volume=-30dB", "-f", "lavfi", "-i",
                            "anoisesrc=duration=40:amplitude=0.02", "-filter_complex", "amix=inputs=2",
                            str(folder / "in" / "raw.wav")], check=True)
            subprocess.run([ffmpeg.find_tool("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=c=navy:s=640x360:d=1", "-frames:v", "1", str(folder / "cover.png")], check=True)
            (folder / "mix.toml").write_text(
                'source = "in/raw.wav"\nstart = "0:02"\nend = "0:35"\nfade_in = 1\nfade_out = 2\nimage = "cover.png"\n',
                encoding="utf-8")
            mix = config.load_mix(folder, SETTINGS)
            report = audio.build(folder, mix, SETTINGS)
            self.assertTrue(report["ok"])
            self.assertLessEqual(report["after_mp3"]["true_peak"], -1.0)
            self.assertAlmostEqual(report["after_mp3"]["lufs"], -14.0, delta=0.25)
            mp4 = video.build(folder, mix, SETTINGS, report)
            self.assertTrue(mp4.exists())

    def test_unreachable_target_report_matches_the_render(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "mix2"
            (folder / "in").mkdir(parents=True)
            subprocess.run([ffmpeg.find_tool("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i",
                            "sine=frequency=220:duration=20,volume=-30dB", str(folder / "in" / "raw.wav")], check=True)
            (folder / "mix.toml").write_text('source = "in/raw.wav"\nstart = "0:01"\nend = "0:18"\ntarget_lufs = -1\n',
                                             encoding="utf-8")
            mix = config.load_mix(folder, SETTINGS)
            report = audio.build(folder, mix, SETTINGS)
            self.assertFalse(report["ok"])
            self.assertEqual(report["audio_filter"], audio.audio_filter(mix, report["gain_db"], report["ceiling_db"]))


class SafetyTests(unittest.TestCase):
    def test_refuses_to_overwrite_input_or_write_outside_out(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "rec.mp3"
            src.write_bytes(b"x")
            for target in (src, Path(d) / "other.mp3"):
                with self.assertRaises(ffmpeg.ToolError):
                    ffmpeg.run_ffmpeg(["-i", str(src), str(target)])
            out = Path(d) / "out"
            out.mkdir()
            with self.assertRaises(ffmpeg.ToolError):  # input inside out/ must not be overwritten either
                (out / "rec.mp3").write_bytes(b"x")
                ffmpeg.run_ffmpeg(["-i", str(out / "rec.mp3"), str(out / "rec.mp3")])

class KeepOldTextTests(unittest.TestCase):
    def test_edited_text_is_kept_as_backup(self):
        from djmix import __main__ as cli
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x_description.txt"
            cli.write_text_keeping_old(f, "generated")
            f.write_text("my edit", encoding="utf-8")
            cli.write_text_keeping_old(f, "generated")
            backups = list(Path(d).glob("x_description.txt.*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "my edit")
            self.assertEqual(f.read_text(encoding="utf-8"), "generated")

class Muse02Tests(unittest.TestCase):
    """Things a first-time agent run stumbled on."""

    def test_empty_fields_leave_no_empty_labels(self):
        tpl = "About {event}.\nEvent details: {event_url}\n\n------\n\n{tracklist}\n"
        text = texts.render_description(tpl, {"event": "X", "event_url": "", "tracklist": ""})
        self.assertEqual(text, "About X.")
        text = texts.render_description(tpl, {"event": "X", "event_url": "https://e", "tracklist": "01. A"})
        self.assertIn("Event details: https://e", text)
        self.assertTrue(text.endswith("01. A"))

    @unittest.skipUnless(_have_ffmpeg(), "ffmpeg is not installed")
    def test_start_and_end_are_optional(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "in").mkdir()
            subprocess.run([ffmpeg.find_tool("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=3",
                            str(folder / "in" / "raw.mp3")], check=True)
            (folder / "mix.toml").write_text('source = "in/raw.mp3"\n', encoding="utf-8")
            mix = config.load_mix(folder, SETTINGS)
            self.assertEqual(mix["start"], "0")
            self.assertAlmostEqual(float(mix["end"]), 3.0, delta=0.2)

    def test_image_fit_filters(self):
        self.assertIn("pad=", video.image_filter({}))
        self.assertIn("crop=1280:720", video.image_filter({"image_fit": "crop"}))
        with self.assertRaises(ValueError):
            video.image_filter({"image_fit": "stretch"})

class ManualAuthTests(unittest.TestCase):
    def test_manual_sign_in_steps(self):
        import json as _json
        from djmix import youtube
        with tempfile.TemporaryDirectory() as d:
            secrets = Path(d) / "client_secrets.json"
            secrets.write_text(_json.dumps({"installed": {
                "client_id": "x.apps.googleusercontent.com", "client_secret": "s", "project_id": "p",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": ["http://localhost"]}}))
            settings = copy.deepcopy(config.DEFAULTS)
            settings["youtube"] = {"client_secrets": str(secrets), "token": str(Path(d) / "sub" / "token.json")}
            url = youtube.manual_start(settings)
            self.assertIn("accounts.google.com", url)
            self.assertIn("code_challenge", url)  # PKCE
            pending = Path(d) / "sub" / "pending_auth.json"
            self.assertEqual(pending.stat().st_mode & 0o777, 0o600)
            self.assertEqual((Path(d) / "sub").stat().st_mode & 0o777, 0o700)
            with self.assertRaises(ValueError):  # not the address the browser ended on
                youtube.manual_finish(settings, "https://example.com/?code=abc")
            self.assertTrue(pending.exists())

class ProxyAndPasteTests(unittest.TestCase):
    def test_requests_transport_returns_httplib2_shape(self):
        import http.server
        import threading
        from djmix import youtube

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(n)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            class FakeCreds:  # AuthorizedSession only needs these
                token = "t"; valid = True; expired = False
                def before_request(self, request, method, url, headers):
                    headers["authorization"] = "Bearer t"
                def refresh(self, request):
                    pass
            http_obj = youtube._RequestsHttp(FakeCreds())
            info, content = http_obj.request(f"http://127.0.0.1:{server.server_port}/x", "POST", body=b"hello",
                                             headers={"content-type": "text/plain"})
            self.assertEqual(info.status, 200)
            self.assertEqual(content, b"hello")
            self.assertEqual(info["content-type"], "application/json")
        finally:
            server.shutdown()

    def test_proxy_switch(self):
        import os
        from djmix import youtube
        keep = {k: os.environ.pop(k, None) for k in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")}
        try:
            self.assertFalse(youtube._behind_proxy())
            os.environ["HTTPS_PROXY"] = "http://proxy.invalid:1"
            self.assertTrue(youtube._behind_proxy())
        finally:
            os.environ.pop("HTTPS_PROXY", None)
            for k, v in keep.items():
                if v is not None:
                    os.environ[k] = v

    def test_title_error_is_helpful_for_unknown_field(self):
        settings = copy.deepcopy(config.DEFAULTS)
        settings["channel"]["title_template"] = "{prefix} {nonsense}"
        with self.assertRaises(ValueError) as ctx:
            texts.build_texts({"event": "E"}, settings, None)
        self.assertIn("title_template", str(ctx.exception))

    def test_partial_information_keeps_what_is_known(self):
        settings = copy.deepcopy(config.DEFAULTS)
        settings["channel"]["title_prefix"] = "My DJ Mix"
        settings["description"]["footer"] = "Links\nhttps://example.com"
        mix = {"event": "Black Decadance", "date": "2026-08-29", "venue": "DecaBar Super", "district": "",
               "city": "", "genre": "", "genre_intro": "", "event_url": ""}
        title, description, tags = texts.build_texts(mix, settings, None)
        self.assertEqual(title, "My DJ Mix (2026.08.29) @ Black Decadance")
        self.assertEqual(description, "A mix from Black Decadance.\n\nRecorded: August 29, 2026 @ DecaBar Super\n\nLinks\nhttps://example.com\n")
        self.assertNotIn("mix", tags)
        # nothing known at all: the title is just the prefix, no leading blank line
        title, description, _ = texts.build_texts({k: "" for k in mix}, settings, None)
        self.assertEqual(title, "My DJ Mix")
        self.assertTrue(description.startswith("Links"))

    def test_tidy(self):
        self.assertEqual(texts.tidy("Show (2026.08.29) -  @ Venue, "), "Show (2026.08.29) @ Venue")
        self.assertEqual(texts.tidy("Techno @ , Tokyo"), "Techno, Tokyo")
        self.assertEqual(texts.tidy("A mix from X - ."), "A mix from X.")
        self.assertEqual(texts.tidy("Mix () - Z"), "Mix - Z")



if __name__ == "__main__":
    unittest.main()
