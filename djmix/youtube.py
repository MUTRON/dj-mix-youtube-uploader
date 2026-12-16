"""YouTube Data API: authorisation, duplicate check, and a PRIVATE upload.

The privacy status is fixed to "private" on purpose: there is no option to change it. Publish in YouTube Studio
after you have checked the video.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

PRIVACY = "private"  # fixed on purpose
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",  # only to check for a video with the same title
]


def _paths(settings: dict) -> tuple[Path, Path]:
    cfg = settings["youtube"]
    return Path(cfg["client_secrets"]).expanduser(), Path(cfg["token"]).expanduser()


REDIRECT = "http://localhost:1/"  # manual sign-in: nothing listens here; the browser shows "can't connect" and the address bar holds the code


def _write_private(path: Path, text: str) -> None:
    """Write a secret file: folder 700, file 600 (never readable by other users, not even briefly)."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    path.chmod(0o600)


def _pending(settings: dict) -> Path:
    return _paths(settings)[1].with_name("pending_auth.json")


def manual_start(settings: dict) -> str:
    """Step 1 of a sign-in for a machine without a browser (for example an AI agent's cloud sandbox).
    Returns the address the person opens on any device. The one-time state is kept in a private file."""
    from google_auth_oauthlib.flow import Flow

    secrets, _ = _paths(settings)
    if not secrets.exists():
        raise FileNotFoundError(f"{secrets} not found. Follow docs/youtube-api-setup.md.")
    flow = Flow.from_client_secrets_file(str(secrets), SCOPES, redirect_uri=REDIRECT)
    url, state = flow.authorization_url(access_type="offline", prompt="consent")
    _write_private(_pending(settings), json.dumps({"state": state, "code_verifier": flow.code_verifier}))
    return url


def manual_finish(settings: dict, redirected_url: str) -> None:
    """Step 2: the person pastes the address the browser ended on (it starts with http://localhost:1/)."""
    from google_auth_oauthlib.flow import Flow

    redirected_url = redirected_url.strip().strip('"\'')
    if redirected_url.startswith("localhost:1/"):  # a phone copies the address without the http://
        redirected_url = "http://" + redirected_url
    if not redirected_url.startswith(REDIRECT):
        raise ValueError(f"paste the whole address the browser ended on; it starts with {REDIRECT}")
    pending = _pending(settings)
    if not pending.exists():
        raise FileNotFoundError("no sign-in is waiting. Run `auth --manual` first.")
    saved = json.loads(pending.read_text(encoding="utf-8"))
    secrets, token = _paths(settings)
    flow = Flow.from_client_secrets_file(str(secrets), SCOPES, redirect_uri=REDIRECT, state=saved["state"])
    flow.code_verifier = saved["code_verifier"]
    os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")  # the redirect is http://localhost; the code never travels over a network
    flow.fetch_token(authorization_response=redirected_url)
    _write_private(token, flow.credentials.to_json())
    pending.unlink()


def _behind_proxy() -> bool:
    keys = ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "DJMIX_FORCE_REQUESTS")  # the last one: for testing
    return any(os.environ.get(k) for k in keys)


class _RequestsHttp:
    """Gives the Google client an httplib2-shaped `request()` that is served by `requests`.
    httplib2 cannot talk through some proxies (for example in cloud sandboxes); `requests` reads the proxy settings."""

    def __init__(self, creds):
        from google.auth.transport.requests import AuthorizedSession
        self.session = AuthorizedSession(creds)

    def request(self, uri, method="GET", body=None, headers=None, redirections=5, connection_type=None):
        import httplib2
        reply = self.session.request(method, uri, data=body, headers=headers, timeout=600)
        info = httplib2.Response({**reply.headers, "status": str(reply.status_code), "reason": reply.reason or ""})
        return info, reply.content


def _client_args(creds) -> dict:
    """Normal machines: the library's default. Behind a proxy: the `requests`-based transport."""
    return {"http": _RequestsHttp(creds)} if _behind_proxy() else {"credentials": creds}


def service(settings: dict):
    """Authorised YouTube client. The first call opens a browser for consent; the token is stored as JSON."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    secrets, token = _paths(settings)
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if not creds or not creds.valid:
        refreshed = False
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                refreshed = True
            except RefreshError:
                print("The saved sign-in expired or was revoked (a consent screen in 'Testing' status expires "
                      "after 7 days). Signing in again.")
        if not refreshed:
            if not secrets.exists():
                raise FileNotFoundError(f"{secrets} not found. Follow docs/youtube-api-setup.md.")
            creds = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES).run_local_server(port=0, timeout_seconds=300)
        _write_private(token, creds.to_json())
    return build("youtube", "v3", **_client_args(creds))


def find_same_title(youtube, title: str) -> str | None:
    """Video id of an upload on the channel with exactly this title, if any."""
    uploads = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0][
        "contentDetails"]["relatedPlaylists"]["uploads"]
    token = None
    while True:
        page = youtube.playlistItems().list(part="snippet", playlistId=uploads, maxResults=50, pageToken=token).execute()
        for item in page["items"]:
            if item["snippet"]["title"] == title:
                return item["snippet"]["resourceId"]["videoId"]
        token = page.get("nextPageToken")
        if not token:
            return None


def upload(youtube, video: Path, title: str, description: str, tags: list[str]) -> str:
    from googleapiclient.http import MediaFileUpload

    body = {"snippet": {"title": title, "description": description, "tags": tags}, "status": {"privacyStatus": PRIVACY}}
    request = youtube.videos().insert(part="snippet,status", body=body,
                                      media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True, mimetype="video/mp4"))
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"uploading {int(status.progress() * 100)}%")
    return response["id"]


def record(folder: Path, video_id: str, video: Path, title: str, description: str, tags: list[str], sound: dict) -> Path:
    path = folder / "out" / "upload.json"
    path.write_text(json.dumps({
        "video_id": video_id, "uploaded_at": dt.datetime.now().isoformat(timespec="seconds"), "file": video.name,
        "privacy_requested": PRIVACY, "title": title, "description": description, "tags": tags, "audio": sound,
    }, indent=1, ensure_ascii=False), encoding="utf-8")
    return path
