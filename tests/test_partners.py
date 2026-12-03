"""A match becomes a private relationship only when both participants agree."""
from test_api import make_client, login_verified, extra_client
from test_jobs import job, put

J = "/api/talk/jobs/bytedance:1/people"
T = "/api/talk/invites"


def test_job_matching_uses_experience_and_explicit_per_job_intent(tmp_path, monkeypatch):
    seeker, _ = make_client(tmp_path, monkeypatch)
    with seeker, extra_client() as mentor, extra_client() as peer, extra_client() as guest:
        put([job(1, title="用户研究实习生"), job(2, title="后端开发实习生")])
        login_verified(seeker, "seeker@example.com")
        mid = login_verified(mentor, "mentor@example.com")["user"]["id"]
        pid = login_verified(peer, "buddy@example.com")["user"]["id"]
        mentor.post("/api/me/onboard",json={"experience":"做过用户访谈和原型测试", "content_confirmed":True, "ask_scope":"pool"})
        peer.patch("/api/jobs/bytedance:1/action",json={"saved":True,"stage":"interview"})
        people = lambda client, why: client.get(J,params={"purpose":why}).json()["people"]
        assert people(guest,"consult") == [] and people(guest,"prepare") == []
        match = people(seeker,"consult")[0]
        assert match["id"] == mid and "用户访谈" in match["evidence"] and "用户研究" in match["tags"]
        assert "mentor" not in str(match) and "邮箱" not in str(match)
        assert people(mentor,"consult")==[] and people(seeker,"prepare")==[]
        assert guest.put(J+"/prepare",json={"active":True}).status_code == 401
        assert peer.put(J+"/prepare",json={"active":True}).json()["joined"]
        assert peer.get(J+"?purpose=prepare").json()["joined"]
        assert peer.get("/api/talk/mine").json()["job_intents"]==[{"job_id":"bytedance:1","title":"用户研究实习生","purpose":"prepare"}]
        assert not seeker.get("/api/talk/mine").json()["job_intents"]
        assert people(peer,"prepare") == []
        assert people(guest,"prepare")[0]["id"]==pid
        assert people(seeker,"consult")[0]["id"] == mid and len(people(seeker,"consult"))==1
        assert guest.get(J.replace(":1",":2")+"?purpose=prepare").json()["total"] == 0
        invite = {"job_id":"bytedance:1","purpose":"prepare","recipient_id":pid,"question":"一起练项目面试吗？"}
        assert seeker.post(T,json={**invite,"job_id":"bytedance:2"}).status_code == 403
        assert seeker.post(T,json={**invite,"purpose":"consult"}).status_code == 403
        assert seeker.post(T,json={**invite,"recipient_id":mid}).status_code == 403
        linked = seeker.post(T,json=invite).json()
        assert linked["purpose"]=="prepare" and linked["job"]["id"]=="bytedance:1"
        assert not peer.put(J+"/prepare",json={"active":False}).json()["joined"]
        assert not people(guest,"prepare")
        assert seeker.post(T,json=invite).status_code == 403
        assert peer.put(J+"/consult",json={"active":True}).status_code == 200
        assert [p["id"] for p in people(guest,"consult")] == [pid]
        peer.put(J+"/consult",json={"active":False})
        mentor.put("/api/talk/topic",json={"topic":"做过多轮用户访谈","publish":True})
        assert people(guest,"consult")[0]["name"] == "话题分享者"
        assert guest.get(J.replace(":1",":2")+"?purpose=consult").json()["total"] == 0


def test_chat_consent_privacy_paging_unread_and_account_deletion(tmp_path,monkeypatch):
    asker, db = make_client(tmp_path,monkeypatch)
    with asker, extra_client() as host, extra_client() as stranger, extra_client() as guest:
        aid = login_verified(asker,"student@example.com")["user"]["id"]
        hid = login_verified(host,"host@example.com")["user"]["id"]
        login_verified(stranger,"stranger@example.com")
        host.put("/api/talk/topic",json={"topic":"项目复盘","publish":True})
        eid = asker.post(T,json={"recipient_id":hid,"question":"怎么梳理项目？"}).json()["id"]
        path = T + "/" + str(eid)
        message = {"text":"从用户访谈开始。","client_id":"reliable-1"}
        assert guest.get(path+"/messages").status_code==401 and stranger.get(path).status_code==404
        assert stranger.get(path+"/messages").status_code==404 and stranger.post(path+"/messages",json=message).status_code==404
        assert host.post(path+"/messages",json=message).status_code==409
        assert asker.post(path+"/respond",json={"action":"chatting"}).status_code==403
        assert host.post(path+"/respond",json={"action":"accepted"}).status_code==409
        thread = host.post(path+"/respond",json={"action":"chatting"}).json()
        assert thread["status"]=="chatting" and "peer_email" not in thread
        assert host.post(path+"/messages",json={**message,"text":"  "}).status_code==422
        mid = host.post(path+"/messages",json=message).json()["id"]
        assert host.post(path+"/messages",json=message).json()["id"]==mid
        assert host.post(path+"/messages",json={**message,"text":"不一样"}).status_code==409
        info = asker.get("/api/talk/mine").json()["exchanges"][0]
        assert info["unread"]==2 and info["last_message"]["text"]==message["text"] and "peer_email" not in info
        assert asker.get(path+"/messages").json()["messages"][-1]["mine"] is False
        assert stranger.put(path+"/read",json={"through":mid}).status_code==404
        assert asker.put(path+"/read",json={"through":mid+99}).status_code==422
        assert asker.put(path+"/read",json={"through":mid}).status_code==200
        assert asker.get(path).json()["unread"]==0 and host.get(path).json()["unread"]==0
        assert asker.post(path+"/messages",json={**message,"text":"我也分享我的复盘"}).status_code==200
        assert host.get(path).json()["unread"]==1
        assert asker.get("/api/talk/activity").json()["read_cursor"]==mid
        with db.connect() as conn:
            conn.executemany("INSERT INTO exchange_messages(exchange_id,sender_id,body) VALUES(?,?,?)",
                             [(eid,aid,str(i)) for i in range(65)])
        page=host.get(path+"/messages").json()
        assert len(page["messages"])==50 and page["has_older"]
        earlier=host.get(path+"/messages",params={"before":page["messages"][0]["id"]}).json()
        assert not earlier["has_older"] and earlier["messages"][-1]["id"]<page["messages"][0]["id"]
        delta=host.get(path+"/messages",params={"after":mid}).json()
        assert delta["has_newer"] and delta["messages"][0]["text"]=="我也分享我的复盘"
        assert stranger.post(path+"/end").status_code==404
        assert host.post(path+"/end").json()["status"]=="closed"
        assert asker.post(path+"/messages",json=message).status_code==409
        assert host.get(path+"/messages").json()["messages"][-1]["kind"]=="event"
        assert host.delete("/api/me").status_code==200
        assert asker.get(path+"/messages").status_code==404
        with db.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM exchange_messages WHERE exchange_id=?",(eid,)).fetchone()[0]==0


def test_one_time_reply_and_decline_never_enable_chat(tmp_path,monkeypatch):
    asker, _ = make_client(tmp_path,monkeypatch)
    with asker, extra_client() as host:
        login_verified(asker,"ask@example.com")
        hid=login_verified(host,"answer@example.com")["user"]["id"]
        host.put("/api/talk/topic",json={"topic":"可以聊增长项目","publish":True})
        for action in ("written","declined"):
            eid=asker.post(T,json={"recipient_id":hid,"question":"增长项目怎么做？"}).json()["id"]
            path=T+"/"+str(eid)
            assert host.post(path+"/respond",json={"action":action,"answer":"会一起看实验数据"}).status_code==200
            assert host.post(path+"/messages",json={"text":"跟进","client_id":"another-1"}).status_code==409
            assert asker.get(path).json()["unread"]==1
            assert "peer_email" not in asker.get(path).json()


def test_reciprocal_and_one_way_matching_offer_sensible_openers(tmp_path,monkeypatch):
    from test_api import freeze_clock
    guide,_=make_client(tmp_path,monkeypatch)
    freeze_clock(monkeypatch,10)
    with guide, extra_client() as learner, extra_client() as stranger:
        login_verified(guide,"guide@example.com")
        lid=login_verified(learner,"learner@example.com")["user"]["id"]
        login_verified(stranger,"stranger@example.com")
        guide.post("/api/me/onboard",json={"experience":"做过增长实验与用户访谈","content_confirmed":True})
        learner.post("/api/me/onboard",json={"looking_for":"想问增长实验怎么做","content_confirmed":True})
        assert learner.post("/api/matches/early").json()["matches"][0]["direction"]=="ask"
        card=guide.post("/api/matches/early").json()["matches"][0]
        assert card["person"]["id"]==lid and card["direction"]=="offer"
        invite=dict(recipient_id=lid,purpose="offer",question="我可以分享增长实验的复盘过程。")
        assert stranger.post(T,json=invite).status_code==403
        assert guide.post(T,json=invite).json()["purpose"]=="offer"
        guide.post("/api/me/onboard",json={"experience":"做过增长实验","looking_for":"想学 SQL","content_confirmed":True})
        learner.post("/api/me/onboard",json={"experience":"做过 SQL 分析","looking_for":"想学增长实验","content_confirmed":True})
        assert guide.get("/api/matches").json()["matches"][0]["direction"]=="mutual"


def test_explicit_match_can_recover_after_an_empty_scheduled_round(tmp_path,monkeypatch):
    from test_api import freeze_clock
    import server.main as main
    user,db=make_client(tmp_path,monkeypatch)
    freeze_clock(monkeypatch,12,day=6)
    with user,extra_client() as newcomer:
        uid=login_verified(user,"searcher@example.com")["user"]["id"]
        user.post("/api/me/onboard",json={"looking_for":"想问模型评测","content_confirmed":True})
        period=main._slot_period(main._latest_due_slot())
        with db.connect() as conn:
            conn.execute("UPDATE users SET last_round_period=?,rounds_used=1 WHERE id=?",(period,uid))
        assert user.get("/api/matches").json()["matches"]==[]
        nid=login_verified(newcomer,"newmentor@example.com")["user"]["id"]
        newcomer.post("/api/me/onboard",json={"experience":"做过模型评测与评估集设计","content_confirmed":True})
        assert user.post("/api/matches/early").json()["matches"][0]["person"]["id"]==nid
        assert user.get("/api/me").json()["pool_pass"]["rounds_used"]==1


def test_recognizable_alias_does_not_reveal_registration_defaults():
    from server.partners import display_name
    email="averylongprivateaddress@example.com"
    member={"id":10,"name":email[:20],"email":email}
    alias=display_name(member)
    assert alias.startswith("搭子 ") and email[:8] not in alias
    assert alias==display_name({**member,"name":email}) and alias!=display_name({**member,"id":11})
    assert display_name({**member,"name":"小陈"})=="小陈"


def test_closed_job_allows_withdrawal_and_keeps_private_history(tmp_path,monkeypatch):
    client, db=make_client(tmp_path,monkeypatch)
    with client, extra_client() as guest:
        put([job(1)])
        login_verified(client,"optin@example.com")
        assert client.put(J+"/prepare",json={"active":True}).status_code==200
        with db.connect() as conn:
            conn.execute("UPDATE jobs SET active=0 WHERE id='bytedance:1'")
        assert client.get(J+"?purpose=prepare").json() == dict(people=[],total=0,joined=True,purpose="prepare",accepting=False)
        assert not guest.get(J+"?purpose=prepare").json()["joined"]
        assert client.put(J+"/prepare",json={"active":True}).status_code==409
        assert client.put(J+"/prepare",json={"active":False}).json()=={"joined":False}
        assert client.get("/api/talk/mine").json()["job_intents"]==[]
