#!/opt/hermes/.venv/bin/python
"""Scheduled SabPuja publishing. Installed in Hermes's private profile after review."""
import argparse
import asyncio
import concurrent.futures
import datetime as dt
import fcntl
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import tempfile

P = pathlib.Path("/opt/data/profiles/sabpujasocial")
spec = importlib.util.spec_from_file_location("dry", P/"scripts/sabpuja-social-dry-run.py")
dry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dry)
Q, R = dry.PRIVATE, dry.REPO
DAYS = [f"2026-12-{i:02}" for i in range(18, 32)]
PLATFORMS = ("instagram", "facebook")
PREFIX = "https://raw.githubusercontent.com/sabpuja/sabpuja-social-content/"
RELEASE = Q/"release-20261217.json"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def window(now):
    return now.date().isoformat() in DAYS and dt.time(7, 0) <= now.time() < dt.time(7, 20)

def clock():
    return dt.datetime.now(dry.TZ)

def due():
    require(window(clock()), "Outside scheduled IST window")

def captions(post):
    tags = post["hashtags"].split()
    require(len(tags) >= 5 and len(set(tags)) == len(tags) and all(re.fullmatch(r"#[\w]+", t) for t in tags), "Invalid hashtags")
    require("#Sabpuja" in tags, "Missing brand tag")
    out = {}
    for platform in PLATFORMS:
        settings = post["platform_settings"][platform]
        require(not settings["comment_enabled"], "Unverified comment action enabled")
        body = post[platform+"_caption"].strip()
        require(bool(body), "Empty caption")
        chosen = [t for t in tags if t != "#Sabpuja"][:4]+["#Sabpuja"] if platform == "instagram" else tags
        out[platform] = body + ("\n\n"+" ".join(chosen) if settings["append_hashtags"] else "")
    require(len(out["instagram"].encode("utf-16-le"))//2 <= 2200 and out["instagram"].count("#") <= 5, "Instagram caption limit")
    return out

def package(sha, approved_sha, day, raw=True):
    folder = R/"content/2026/12-december"/day
    rel = folder.relative_to(R).as_posix()
    require(subprocess.run(["git","-C",str(R),"diff","--quiet",approved_sha,sha,"--",rel]).returncode == 0, "Approved package changed")
    post = json.loads(subprocess.check_output([dry.PY,str(R/"scripts/get_daily_post.py"),"--date",day],text=True,timeout=180))
    require(post["status"] == "eligible" and post["approved"] and post["manifest_status"] == "ready" and post["git_commit_sha"] == sha, "Package not approved")
    require(post["publishing_enabled"] and not post["dry_run"], "Live publishing disabled")
    require(post["date"] == day and post["post_id"] == "sabpuja-"+day and post["scheduled_publish_time"] == "07:00" and post["timezone"] == "Asia/Kolkata", "Schedule mismatch")
    require(set(post["enabled_platforms"]) == set(PLATFORMS), "Both platform flags required")
    m = read(folder/"post.json")
    alt = read(folder/"alt-text.json")
    qa = read(folder/"render-qa.json")
    slides = [f"slide-{i:02}.jpg" for i in range(1,8)]
    require(m["media"]["slides"] == slides and len(qa)==7 and [x["slide"] for x in qa]==list(range(1,8)) and all(not x["overflow"] for x in qa), "Slide QA mismatch")
    require(set(alt)==set(slides) and all(isinstance(t,str) and 0<len(t)<=1000 for t in alt.values()), "Invalid alt text")
    paths = [rel+"/"+n for n in slides]
    require(post["image_urls"] == [PREFIX+sha+"/"+n for n in paths], "Immutable URLs mismatch")
    if raw:
        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
            list(pool.map(lambda n: dry.verify_raw(sha,n),paths))
    return post, captions(post), [alt[n] for n in slides]

async def connect():
    from hermes_cli.mcp_config import _get_mcp_servers, _resolve_mcp_server_config
    from tools.mcp_tool_discovery import _connect_server
    cfg = _resolve_mcp_server_config(_get_mcp_servers()["composio-social"])
    cfg["transport"] = "sse"
    server = await _connect_server("composio-social",cfg)
    async def call(slug, args):
        try:
            r = await asyncio.wait_for(server.session.call_tool("COMPOSIO_MULTI_EXECUTE_TOOL", {
                "tools":[{"tool_slug":slug,"arguments":args}],
                "sync_response_to_workbench":False,
                "thought":"Execute approved SabPuja scheduled carousel",
                "current_step":slug,"current_step_metric":"0/1"}),timeout=180)
            x = json.loads(r.model_dump(mode="json")["content"][0]["text"])
            rows=x.get("data",{}).get("results",[])
            row=rows[0].get("response",{}) if len(rows)==1 else {}
            require(x.get("successful") is True and row.get("successful") is True, slug+" rejected")
            return row["data"]
        except Exception as e:
            # Provider responses can contain private data. Do not emit raw payloads.
            raise RuntimeError(slug+" failed ("+type(e).__name__+")") from None
    return server,call

async def verify_target(call,platform,targets):
    target = targets[platform]
    if platform == "instagram":
        v = await call("INSTAGRAM_GET_USER_INFO",{"ig_user_id":target["id"],"fields":"id,username,account_type"})
        require(str(v.get("id"))==str(target["id"]) and v.get("username")=="sabpujaofficial" and v.get("account_type") in ("BUSINESS","CREATOR","MEDIA_CREATOR"), "Instagram target mismatch")
    else:
        v = await call("FACEBOOK_LIST_MANAGED_PAGES",{})
        require(any(str(p.get("id"))==str(target["id"]) and p.get("name")=="SabPuja" and "CREATE_CONTENT" in p.get("tasks",[]) for p in v["data"]), "Facebook target mismatch")

async def publish(call, platform, target, post, message, alt, record_id, time_guard=due):
    urls = post["image_urls"]
    account = target["id"]
    if platform == "instagram":
        async def wait(cid):
            for _ in range(15):
                status = (await call("INSTAGRAM_GET_POST_STATUS",{"creation_id":cid})).get("status_code")
                if status=="FINISHED":
                    return
                require(status=="IN_PROGRESS", "Instagram container processing failure")
                await asyncio.sleep(4)
            raise RuntimeError("Instagram container timeout")
        children=[]
        for url, description in zip(urls,alt):
            time_guard()
            d=await call("INSTAGRAM_POST_IG_USER_MEDIA",{"ig_user_id":account,"image_url":url,"is_carousel_item":True,"alt_text":description})
            cid=d["id"]
            await wait(cid)
            children.append(cid)
        time_guard()
        parent=await call("INSTAGRAM_CREATE_CAROUSEL_CONTAINER",{"ig_user_id":account,"children":children,"caption":message})
        await wait(parent["id"])
        time_guard()
        result=await call("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH",{"ig_user_id":account,"creation_id":parent["id"],"max_wait_seconds":60,"poll_interval_seconds":3})
        remote=result["id"]
        record_id(remote)
        v=await call("INSTAGRAM_GET_IG_MEDIA",{"ig_media_id":remote,"fields":"id,caption,media_type,children,permalink"})
        require(str(v.get("id"))==str(remote) and v.get("media_type")=="CAROUSEL_ALBUM" and len(v.get("children",{}).get("data",[]))==7 and v.get("caption","").strip()==message, "Instagram readback mismatch")
    else:
        time_guard()
        result=await call("FACEBOOK_CREATE_MULTI_PHOTO_POST",{"page_id":account,"photo_urls":urls,"message":message})
        remote=result["post_id"]
        record_id(remote)
        require(len(result.get("uploaded_photo_ids",[]))==7,"Facebook photo count mismatch")
        v=await call("FACEBOOK_GET_POST",{"post_id":remote,"page_id":account,"fields":"id,message,attachments{subattachments,media_type,target},permalink_url"})
        count=sum(len(a.get("subattachments",{}).get("data",[])) or 1 for a in v.get("attachments",{}).get("data",[]))
        require(str(v.get("id"))==str(remote) and v.get("message","").strip()==message and count==7,"Facebook readback mismatch")
    return remote

async def platform_attempt(db, call, platform, target, post, message, alt, sha, time_guard=due):
    pid=post["post_id"]
    if not dry.claim(db,pid,platform,sha):
        return {"status":"held","previous":db.execute("SELECT status FROM ledger WHERE post_id=? AND platform=?",(pid,platform)).fetchone()[0]}
    remote=None
    def record_id(r):
        nonlocal remote
        require(isinstance(r,str) and bool(r), "Missing remote ID")
        remote=r
        db.execute("UPDATE ledger SET remote_id=? WHERE post_id=? AND platform=? AND status='in_flight'",(r,pid,platform))
    try:
        result=await publish(call,platform,target,post,message,alt,record_id,time_guard)
        dry.outcome(db,pid,platform,"published",result)
        return {"status":"published","slides":7}
    except Exception as e:
        dry.outcome(db,pid,platform,"uncertain",remote)
        return {"status":"uncertain","error":str(e),"remote_id_recorded":bool(remote)}

async def run(check=False):
    if not check and not window(clock()):
        return {"status":"outside_window","publish_calls":0}
    os.umask(0o077)
    with (Q/"runner.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        release=read(RELEASE)
        require(release["dates"]==DAYS and release["enabled"] is True,"Release disabled or invalid")
        sha=dry.sync_repo()
        approved=release["sha"]
        require(re.fullmatch(r"[0-9a-f]{40}",approved) is not None,"Invalid approval commit")
        require(subprocess.run(["git","-C",str(R),"merge-base","--is-ancestor",approved,sha]).returncode==0,"Approval commit not in main")
        require(subprocess.run(["git","-C",str(R),"diff","--quiet",approved,sha,"--","scripts","schemas"]).returncode==0,"Reviewed validation code changed")
        subprocess.run([dry.PY,str(R/"scripts/validate_content.py")],check=True,timeout=180,stdout=subprocess.DEVNULL)
        dry.verify_raw(sha,"calendar.json")
        days=DAYS if check else [clock().date().isoformat()]
        packages=[package(sha,approved,d) for d in days]
        targets=read(Q/"verified-targets.json")
        server,call=await connect()
        try:
            if check:
                for platform in PLATFORMS:
                    await verify_target(call,platform,targets)
                return {"status":"PASS","packages":len(packages),"images":7*len(packages),"account_checks":2,"publish_calls":0,"sha":sha}
            post,messages,alt=packages[0]
            require(clock().date().isoformat()==post["date"],"Date changed")
            db=dry.db_open(Q/"publishing.sqlite3")
            try:
                results={}
                for platform in PLATFORMS:
                    try:
                        due()
                        await verify_target(call,platform,targets)
                        results[platform]=await platform_attempt(db,call,platform,targets[platform],post,messages[platform],alt,sha)
                    except Exception as e:
                        results[platform]={"status":"blocked","error":str(e)}
                return {"status":"complete","date":post["date"],"results":results}
            finally:
                db.close()
        finally:
            await server.shutdown()

async def selftest():
    assert not window(dt.datetime(2026,12,17,7,0))
    assert not window(dt.datetime(2026,12,18,6,59))
    assert window(dt.datetime(2026,12,18,7,0))
    assert not window(dt.datetime(2026,12,18,7,20))
    assert not window(dt.datetime(2027,1,1,7,0))
    post={"post_id":"fixture","image_urls":[str(i) for i in range(7)],"hashtags":"#a #b #c #d #e #Sabpuja","instagram_caption":"Hello","facebook_caption":"Hello","platform_settings":{p:{"append_hashtags":True,"comment_enabled":False} for p in PLATFORMS}}
    messages=captions(post)
    assert messages["instagram"].count("#")==5 and messages["facebook"].count("#")==6
    calls=[]
    async def fake(slug,args):
        calls.append(slug)
        if slug=="INSTAGRAM_POST_IG_USER_MEDIA": return {"id":str(len(calls))}
        if slug=="INSTAGRAM_GET_POST_STATUS": return {"status_code":"FINISHED"}
        if slug=="INSTAGRAM_CREATE_CAROUSEL_CONTAINER":
            assert len(args["children"])==7
            return {"id":"parent"}
        if slug=="INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH": return {"id":"ig"}
        if slug=="INSTAGRAM_GET_IG_MEDIA": return {"id":"ig","media_type":"CAROUSEL_ALBUM","caption":messages["instagram"],"children":{"data":[{}]*7}}
        if slug=="FACEBOOK_CREATE_MULTI_PHOTO_POST":
            assert args["photo_urls"]==post["image_urls"]
            return {"post_id":"fb","uploaded_photo_ids":["1"]*7}
        if slug=="FACEBOOK_GET_POST": return {"id":"fb","message":messages["facebook"],"attachments":{"data":[{"subattachments":{"data":[{}]*7}}]}}
        raise RuntimeError("Unexpected fixture call")
    async def bad(slug,args):
        raise RuntimeError("Fixture failure")
    with tempfile.TemporaryDirectory() as t:
        db=dry.db_open(pathlib.Path(t)/"ledger.sqlite")
        for p in PLATFORMS:
            r=await platform_attempt(db,fake,p,{"id":"fixture"},post,messages[p],["alt"]*7,"a"*40,lambda:None)
            assert r["status"]=="published"
        before=len(calls)
        assert (await platform_attempt(db,fake,"instagram",{"id":"fixture"},post,messages["instagram"],["alt"]*7,"a"*40,lambda:None))["status"]=="held"
        assert len(calls)==before
        other=dict(post,post_id="failure")
        assert (await platform_attempt(db,bad,"instagram",{"id":"fixture"},other,messages["instagram"],["alt"]*7,"a"*40,lambda:None))["status"]=="uncertain"
        assert (await platform_attempt(db,fake,"instagram",{"id":"fixture"},other,messages["instagram"],["alt"]*7,"a"*40,lambda:None))["status"]=="held"
        assert (await platform_attempt(db,fake,"facebook",{"id":"fixture"},other,messages["facebook"],["alt"]*7,"a"*40,lambda:None))["status"]=="published"
        db.close()
    return {"status":"PASS","checks":["date/time gate","hashtag limit","Instagram 7-image sequence","Facebook 7-photo post","readback","duplicate prevention","uncertain hold","platform isolation"],"publish_calls":0}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--check",action="store_true")
    modes.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    result=asyncio.run(selftest() if args.self_test else run(args.check))
    print(json.dumps(result,ensure_ascii=True),flush=True)
    if result.get("status")=="complete" and any(x["status"] in ("uncertain","blocked") for x in result["results"].values()):
        raise SystemExit(1)
