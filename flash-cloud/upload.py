import argparse
import datetime as dt
import json
import os
import random
import sys
import urllib.parse
import urllib.request
from pathlib import Path

CHANNEL_HANDLE="zenly8550"
JST=dt.timezone(dt.timedelta(hours=9))

def request(url, method="GET", data=None, headers=None):
    req=urllib.request.Request(url,data=data,headers=headers or {},method=method)
    try:
        with urllib.request.urlopen(req,timeout=180) as res:
            return res.headers,res.read()
    except urllib.error.HTTPError as exc:
        import re
        stage="token" if urllib.parse.urlparse(url).hostname=="oauth2.googleapis.com" else "youtube_api"
        reason="unknown"
        try:
            error=json.loads(exc.read()).get("error")
            if isinstance(error,dict):
                details=error.get("errors",[])
                error=details[0].get("reason") if details else error.get("status")
            if isinstance(error,str) and re.fullmatch(r"[A-Za-z0-9_]{1,80}",error):
                reason=error
        except (ValueError,KeyError,IndexError,TypeError):
            pass
        print("API stage:",stage,"reason:",reason,file=sys.stderr,flush=True)
        raise

def json_call(url, token):
    return json.loads(request(url,headers={"Authorization":"Bearer "+token})[1])

def api(path, params, token):
    return json_call("https://www.googleapis.com/youtube/v3/"+path+"?"+urllib.parse.urlencode(params),token)

def run(args):
    client={k:os.environ.get(k,"") for k in ("YOUTUBE_CLIENT_ID","YOUTUBE_CLIENT_SECRET","YOUTUBE_REFRESH_TOKEN")}
    if not all(client.values()):
        raise ValueError("OAuth secrets are missing")
    payload=urllib.parse.urlencode({"client_id":client["YOUTUBE_CLIENT_ID"],"client_secret":client["YOUTUBE_CLIENT_SECRET"],
                                    "refresh_token":client["YOUTUBE_REFRESH_TOKEN"],"grant_type":"refresh_token"}).encode()
    _,body=request("https://oauth2.googleapis.com/token","POST",payload,{"Content-Type":"application/x-www-form-urlencoded"})
    token=json.loads(body)["access_token"]
    mine=api("channels",{"part":"id,contentDetails","mine":"true"},token).get("items",[])
    target=api("channels",{"part":"id","forHandle":CHANNEL_HANDLE},token).get("items",[])
    if len(target)!=1 or target[0]["id"] not in {x["id"] for x in mine}:
        raise ValueError("Authorized channel does not match @zenly8550")
    channel=next(x for x in mine if x["id"]==target[0]["id"])
    print("Channel verified:",channel["id"],flush=True)
    if args.check:
        return
    now=dt.datetime.now(JST)
    publish=dt.datetime.combine(dt.date.fromisoformat(args.date),dt.time(18),JST)
    if publish<=now:
        raise ValueError("Scheduled time has passed; upload skipped")
    kids=os.environ.get("FLASH_MADE_FOR_KIDS","").lower()
    if kids not in ("yes","no"):
        raise ValueError("Set FLASH_MADE_FOR_KIDS to yes or no")
    level=random.Random(args.date).choice([8,7,6,5,4])
    title=f"【フラッシュ暗算 {level}級】{args.date} に挑戦 #Shorts"
    playlist=channel["contentDetails"]["relatedPlaylists"]["uploads"]
    recent=api("playlistItems",{"part":"snippet","playlistId":playlist,"maxResults":50},token)
    duplicates = [x for x in recent.get("items", []) if x["snippet"]["title"] == title]
    for existing in duplicates:
        # The owner canceled this exact prior reservation on 2026-12-31.
        # A retained private, unscheduled copy may be ignored ONLY for this
        # known ID/date, and only after checking its real YouTube status.
        existing_id = existing["snippet"].get("resourceId", {}).get("videoId")
        if args.date == "2026-12-31" and existing_id == "aIMrLcpxCo4":
            items = api("videos", {"part": "snippet,status", "id": existing_id}, token).get("items", [])
            if (len(items) == 1 and items[0]["id"] == existing_id
                    and items[0]["snippet"]["channelId"] == channel["id"]
                    and items[0]["status"].get("privacyStatus") == "private"
                    and not items[0]["status"].get("publishAt")):
                print("Owner-canceled original is private and unscheduled; replacement allowed.", flush=True)
                continue
        raise ValueError("A video with this title already exists; upload skipped")
    description="今日のフラッシュ暗算に挑戦！"
    if kids=="no":
        description+="答えをコメントで教えてね。"
    description+="\nhttps://flash-anzan.minamiryota1007.chatgpt.site/"
    metadata={"snippet":{"title":title,"description":description,"categoryId":"27"},
              "status":{"privacyStatus":"private","publishAt":publish.isoformat(),"selfDeclaredMadeForKids":kids=="yes"}}
    content=Path(args.file).read_bytes()
    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json; charset=UTF-8",
             "X-Upload-Content-Type":"video/mp4","X-Upload-Content-Length":str(len(content))}
    h,_=request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status","POST",
                json.dumps(metadata,ensure_ascii=False).encode(),headers)
    location=h["Location"]
    if urllib.parse.urlparse(location).scheme!="https" or not urllib.parse.urlparse(location).hostname.endswith(".googleapis.com"):
        raise ValueError("Unexpected upload destination")
    _,result=request(location,"PUT",content,{"Authorization":"Bearer "+token,"Content-Type":"video/mp4"})
    video_id=json.loads(result)["id"]
    print("Uploaded: https://www.youtube.com/watch?v="+video_id,flush=True)
    item=api("videos",{"part":"status","id":video_id},token).get("items",[])
    if not item or not item[0]["status"].get("publishAt"):
        raise ValueError("Schedule not confirmed; inspect YouTube Studio before retrying")
    print("Scheduled:",item[0]["status"]["publishAt"],flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    p.add_argument("--date")
    p.add_argument("--file",default="anzan.mp4")
    args=p.parse_args()
    try:
        run(args)
    except Exception as exc:
        if isinstance(exc,ValueError):
            print(str(exc),file=sys.stderr)
        elif isinstance(exc,urllib.error.HTTPError):
            print("Google API HTTP error:",exc.code,"Check credentials and Studio before retrying.",file=sys.stderr)
        else:
            print("Failed:",type(exc).__name__,"Check Studio before retrying.",file=sys.stderr)
        sys.exit(1)
