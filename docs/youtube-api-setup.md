# YouTube API setup (once, by a human)

The upload needs permission from your Google account. This is the only part an AI agent cannot do for you,
because you must click "Allow" in a browser. It takes about 10 minutes.

1. Open the [Google Cloud Console](https://console.cloud.google.com) and create a project (any name).
2. "APIs & Services" -> "Library" -> enable **YouTube Data API v3**.
3. "APIs & Services" -> "OAuth consent screen" -> set it up (External is fine).
   Under "Audience"/"Test users", add **your own Google account**.
4. "APIs & Services" -> "Credentials" -> "Create credentials" -> "OAuth client ID" -> application type **Desktop app**.
5. Download the JSON and save it as `~/.config/djmix/client_secrets.json` (the path in `config.toml`).
6. Run `python3 -m djmix auth`. A browser opens; sign in and allow. A token is saved to `~/.config/djmix/token.json`.

## Signing in on a machine without a browser (an AI agent's cloud sandbox)

If the tool runs somewhere you cannot see a browser, use the two-step sign-in. You do the click on your own phone or computer.

1. Put `client_secrets.json` where the tool expects it (the path in `config.toml`).
2. Run `python3 -m djmix auth --manual`. It prints an address.
3. Open that address on any device, sign in to Google and press **Allow**.
4. The browser then shows a page that cannot be reached (`localhost:1`). **That is expected.** Copy the **whole address** from the address bar.
5. Run `python3 -m djmix auth --code "<that address>"`. The token is saved.

The address you copy contains a one-time code. It is useless on its own: it works once, within minutes, only together with the
private file the first step wrote (`pending_auth.json`, deleted afterwards). It is not the token. Do not post it publicly.
When you no longer use the tool, remove its access at https://myaccount.google.com/permissions.

**Optional:** if the same Google OAuth client is also used by other tools of yours, create a second "Desktop app" client just for the
cloud agent. Removing access on the permissions page applies to the whole app, so every tool using the same client would have to
sign in again; deleting the separate client cuts only the cloud agent. If this client is used only by this tool, skip this.


The token is limited on purpose to two permissions (upload and read-only). It cannot delete or change videos on your YouTube channel.
If you want to remove a test upload, use YouTube Studio.

Both files are secrets. They are outside the repository and are listed in `.gitignore`. Never share or commit them.

## Pitfalls we hit

| Symptom | Cause | Fix |
|---|---|---|
| `Error 403: access_denied` at sign-in | The consent screen is in "Testing" and your account is not a test user | Add your account under test users, run `auth` again |
| `RefreshError: invalid_grant` about a week later | In "Testing" status, refresh tokens expire after 7 days | Delete `token.json` and run `auth` again. For a lasting fix, publish the consent screen to production (personal use: you will see an "unverified app" warning, which is expected) |
| Uploaded video is not what you expected | The tool always uploads as **private** | Check it, then publish in YouTube Studio yourself |
