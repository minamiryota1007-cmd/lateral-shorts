"""One-time authorized replacement: keep the prior video private, never delete it."""
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path
from upload import request, json_call, api, CHANNEL_HANDLE, JST

OLD = "aIMrLcpxCo4"
DATE = "2026-12-31"
PUBLISH = dt.datetime(2026, 12, 31, 18, tzinfo=JST)
TITLE = "【フラッシュ暗算 7級】2026-12-31 に挑戦 #Shorts"
MARKER = TITLE + "（差し替え準備・非公開）"
WRITE_SCOPES = {"https://www.googleapis.com/auth/youtube",
                "https://www.googleapis.com/auth/youtube.force-ssl",
                "https://www.googleapis.com/auth/youtubepartner"}
STATUS_KEYS = ("privacyStatus", "license", "embeddable", "publicStatsViewable",
               "selfDeclaredMadeForKids", "containsSyntheticMedia")
SNIPPET_KEYS = ("title", "description", "tags", "categoryId",
                "defaultLanguage", "defaultAudioLanguage")

def deadline():
    now = dt.datetime.now(JST)
    if now.date().isoformat() != DATE or (PUBLISH-now).total_seconds() < 1800:
        raise ValueError("Outside authorized date / safe cutoff; no replacement")

def authorize():
    payload = urllib.parse.urlencode({
        "client_id": os.environ["YOUTUBE_CLIENT_ID"],
        "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).encode()
    _, body = request("https://oauth2.googleapis.com/token", "POST", payload,
                      {"Content-Type": "application/x-www-form-urlencoded"})
    response = json.loads(body)
    token = response["access_token"]
    scopes = response.get("scope")
    if not scopes:
        # Request goes only to Google's own OAuth server, never print the token.
        info = json_call("https://oauth2.googleapis.com/tokeninfo?" +
                         urllib.parse.urlencode({"access_token": token}), token)
        scopes = info.get("scope", "")
    if not WRITE_SCOPES.intersection(scopes.split()):
        raise ValueError("Existing OAuth lacks videos.update permission; original reservation untouched, no upload")
    print("Existing OAuth permits video metadata update", flush=True)
    return token

def video(id, token):
    items = api("videos", {"part": "snippet,status,processingDetails", "id": id},
                token).get("items", [])
    if len(items) != 1 or items[0]["id"] != id:
        raise ValueError("Cannot uniquely verify requested video")
    return items[0]

def is_reserved(v):
    status = v["status"]
    at = status.get("publishAt")
    return status.get("privacyStatus") == "private" and bool(at) and (
        dt.datetime.fromisoformat(at.replace("Z", "+00:00")) == PUBLISH)

def is_unscheduled(v):
    status = v["status"]
    return status.get("privacyStatus") == "private" and not status.get("publishAt")

def status_payload(v, schedule):
    status = {k: v["status"][k] for k in STATUS_KEYS if k in v["status"]}
    status["privacyStatus"] = "private"
    if schedule:
        status["publishAt"] = PUBLISH.isoformat()
    return status

def snippet_payload(v, title):
    snip = {k: v["snippet"][k] for k in SNIPPET_KEYS if k in v["snippet"]}
    snip["title"] = title
    return snip

def update(v, token, schedule, title=None):
    data = {"id": v["id"], "status": status_payload(v, schedule)}
    parts = "status"
    if title is not None:
        data["snippet"] = snippet_payload(v, title)
        parts = "snippet,status"
    _, body = request("https://www.googleapis.com/youtube/v3/videos?" +
                      urllib.parse.urlencode({"part": parts}), "PUT",
                      json.dumps(data, ensure_ascii=False).encode(),
                      {"Authorization": "Bearer "+token, "Content-Type": "application/json"})
    return json.loads(body)

def upload_private(v, token, file):
    content = Path(file).read_bytes()
    metadata = {"snippet": snippet_payload(v, MARKER),
                "status": status_payload(v, False)}
    headers = {"Authorization": "Bearer "+token, "Content-Type": "application/json; charset=UTF-8",
               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(content))}
    res, _ = request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                     "POST", json.dumps(metadata, ensure_ascii=False).encode(), headers)
    location = res["Location"]
    parsed = urllib.parse.urlparse(location)
    if parsed.scheme != "https" or not parsed.hostname.endswith(".googleapis.com"):
        raise ValueError("Unexpected upload endpoint")
    _, body = request(location, "PUT", content,
                      {"Authorization": "Bearer "+token, "Content-Type": "video/mp4"})
    new_id = json.loads(body)["id"]
    print("PRIVATE_DRAFT_ID:", new_id, flush=True)
    return new_id

def run():
    deadline()
    token = authorize()
    mine = api("channels", {"part": "id,contentDetails", "mine": "true"}, token).get("items", [])
    target = api("channels", {"part": "id", "forHandle": CHANNEL_HANDLE}, token).get("items", [])
    if len(target) != 1 or target[0]["id"] not in {x["id"] for x in mine}:
        raise ValueError("Channel mismatch; stopped")
    channel = next(x for x in mine if x["id"] == target[0]["id"])
    old = video(OLD, token)
    if (old["snippet"]["channelId"] != channel["id"] or old["snippet"]["title"] != TITLE
            or not is_reserved(old) or old["status"].get("madeForKids") is True):
        raise ValueError("Original video did not match the expected reservation; no changes")
    # No replacement if a previous attempt already made a draft or another same-day title exists.
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    recent = api("playlistItems", {"part": "snippet","playlistId": playlist,"maxResults": 50}, token)
    matched = [x for x in recent.get("items",[]) if x["snippet"]["title"] in (TITLE, MARKER)]
    if any(x["snippet"].get("resourceId", {}).get("videoId") != OLD for x in matched):
        raise ValueError("Another same-day video/draft exists; no changes")
    print("ORIGINAL_VERIFIED:", OLD, old["status"]["publishAt"], flush=True)
    new_id = upload_private(old, token, sys.argv[1])
    if new_id == OLD:
        raise ValueError("Unexpected upload ID; no changes to reservation")
    # Do not disrupt the reserved original until the replacement is processed and private.
    for _ in range(24):
        new = video(new_id, token)
        if not is_unscheduled(new) or new["snippet"]["channelId"] != channel["id"]:
            raise ValueError("Private replacement state unexpected; original untouched")
        upload_state = new["status"].get("uploadStatus")
        process_state = new.get("processingDetails", {}).get("processingStatus")
        if upload_state == "processed" or process_state == "succeeded":
            break
        if upload_state in ("failed", "rejected", "deleted") or process_state in ("failed", "terminated"):
            raise ValueError("Replacement processing failed; original reservation untouched")
        time.sleep(5)
    else:
        raise ValueError("Replacement not processed within safe wait; original reservation untouched")
    deadline()
    old = video(OLD, token)
    if not is_reserved(old) or old["snippet"]["title"] != TITLE:
        raise ValueError("Original reservation changed meanwhile; replacement stays private")
    try:
        # Cancel only the known old reservation; retain its underlying video.
        update(old, token, False)
        old_after = video(OLD, token)
        if not is_unscheduled(old_after):
            raise ValueError("Original reservation cancellation not confirmed")
        print("ORIGINAL_PRIVATE_UNSCHEDULED:", OLD, flush=True)
        deadline()
        update(new, token, True, TITLE)
        final = video(new_id, token)
        if not is_reserved(final) or final["snippet"]["title"] != TITLE:
            raise ValueError("New reservation not confirmed")
    except Exception:
        # Read back after any uncertain response. Restore the original only if
        # new is confirmed private/unscheduled, to avoid two public reservations.
        try:
            final = video(new_id, token)
            old_after = video(OLD, token)
            if is_reserved(final) and is_unscheduled(old_after) and final["snippet"]["title"] == TITLE:
                print("REPLACEMENT_CONFIRMED:", new_id, final["status"]["publishAt"], flush=True)
                return
            if is_unscheduled(final) and is_unscheduled(old_after):
                deadline()
                update(old_after, token, True)
                if is_reserved(video(OLD, token)):
                    print("ORIGINAL_RESERVATION_RESTORED:", OLD, flush=True)
            elif is_reserved(old_after) and is_unscheduled(final):
                print("ORIGINAL_RESERVATION_RETAINED:", OLD, flush=True)
            else:
                print("STATE_REQUIRES_REVIEW: inspect both known video IDs; do not retry", flush=True)
        except Exception:
            print("STATE_REQUIRES_REVIEW: could not verify both videos; do not retry", flush=True)
        raise
    print("REPLACEMENT_CONFIRMED:", new_id, final["status"]["publishAt"], flush=True)
    print("PUBLIC_URL: https://www.youtube.com/watch?v="+new_id, flush=True)

if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(str(exc) if isinstance(exc, ValueError) else "Stopped: "+type(exc).__name__,
              file=sys.stderr, flush=True)
        sys.exit(1)
