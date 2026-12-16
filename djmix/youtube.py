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
            creds = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES).run_local_server(port=0)
        token.parent.mkdir(parents=True, exist_ok=True, mode=0o700)  # only you can open the folder
        fd = os.open(token, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # never readable by others, not even briefly
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
        token.chmod(0o600)
    return build("youtube", "v3", credentials=creds)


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
