import json
from concurrent.futures import ThreadPoolExecutor

from server.intent import infer_tags, split_intro
from server.matching import rank_matches
from test_api import extra_client, freeze_clock, login_verified, make_client


def test_intent_confirmation_ranking_and_legacy_data(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    sentence = "我做过 SQL 用户留存分析，想知道增长产品实习生每天怎么排需求。"
    with client:
        draft = client.post("/api/talk/preview-intro", json={"text":sentence})
        assert draft.status_code == 200 and "SQL" in draft.json()["profile"]["experience"]
        assert client.post("/api/me/parse-intro", json={"text":sentence}).status_code == 401
        assert client.post("/api/me/onboard", json={"intro":sentence,"content_confirmed":True}).status_code == 401
        assert client.get("/api/me").status_code == 401
        login_verified(client, "seeker@example.com")
        parsed = client.post("/api/me/parse-intro", json={"text": sentence}).json()["profile"]
        assert "SQL" in parsed["experience"] and "增长" not in parsed["experience"]
        assert "产品" in parsed["looking_for"] and "SQL" not in parsed["looking_for"]
        assert "产品" in parsed["learn_tags"] and "产品" not in parsed["tags"]
        seeker = client.post("/api/me/onboard", json={**parsed, "content_confirmed": True}).json()["user"]
        assert seeker["role"] != "产品"
        candidates = [
            dict(id=2, experience="做过 SQL 用户留存分析", looking_for="", tags=["SQL"]),
            dict(id=3, experience="做过增长产品的需求排期", looking_for="", tags=["产品"]),
        ]
        ranking = rank_matches(seeker, candidates)
        assert [r["candidate_id"] for r in ranking] == [3]
        assert "都在做" not in ranking[0]["reason"]
        with db.connect() as conn:
            conn.execute("""UPDATE users SET intro=?,experience=?,looking_for=?,skills=?,wants=?,role='产品',
                tags=? WHERE id=?""", (*[sentence]*5,json.dumps(["产品","增长"]),seeker["id"]))
        db.init_db()
        db.init_db()
        user = client.get("/api/me").json()["user"]
        assert (user["experience"],user["looking_for"]) == split_intro(sentence)
        assert user["intro"] == sentence and not user["role"] and "增长" not in user["tags"]
        assert split_intro("想转产品，我也做过 SQL") == ("我也做过 SQL", "想转产品")
        assert split_intro("想转产品也做过 SQL") == ("也做过 SQL", "想转产品")
        assert split_intro("想知道你做过哪些分析") == ("", "想知道你做过哪些分析")
        assert "AI" not in infer_tags("email") and "AI" in infer_tags("做过 AI 评测")
        for offer, want in [("", "想问用户访谈怎么准备"), ("做过用户访谈", "")]:
            saved = client.post("/api/me/onboard", json=dict(experience=offer, looking_for=want,content_confirmed=True)).json()["user"]
            assert saved["profile_complete"] and saved["experience"] == offer and saved["looking_for"] == want


def test_consent_inbox_delivery_retries_decisions_and_private_notes(tmp_path, monkeypatch):
    sender, _ = make_client(tmp_path, monkeypatch)
    freeze_clock(monkeypatch, 10)
    with sender, extra_client() as host, extra_client() as stranger:
        login_verified(sender, "student@example.com")
        hid = login_verified(host, "mentor@example.com")["user"]["id"]
        login_verified(stranger, "third@example.com")
        assert sender.get("/api/talk/topics").json()["topics"] == []
        payload = {"recipient_id":hid, "question":"增长产品的需求怎么排期？", "allow_email":True}
        assert sender.post("/api/talk/invites", json=payload).status_code == 403
        host.put("/api/talk/topic", json={"publish":True,"topic":"做过增长产品需求排期"})
        assert sender.get("/api/talk/topics?q=需求").json()["topics"] == [{"user_id":hid,"topic":"做过增长产品需求排期"}]
        assert sender.get("/api/talk/topics?q=视觉设计").json()["topics"] == []
        # The mail fixture fails to send notices; two simultaneous submissions still create one inbox item.
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: sender.post("/api/talk/invites", json=payload).json(), range(2)))
        eid = results[0]["id"]
        assert results[1]["id"] == eid
        invitation = host.get("/api/talk/mine").json()["exchanges"][0]
        assert invitation["incoming"] and invitation["mail_state"] == "failed" and invitation["status"] == "pending"
        assert "peer_email" not in invitation and stranger.get("/api/talk/mine").json()["exchanges"] == []
        path = f"/api/talk/invites/{eid}"
        assert stranger.post(path + "/respond",json={"action":"accepted"}).status_code == 404
        assert sender.post(path + "/respond",json={"action":"accepted"}).status_code == 403
        assert host.post(path + "/notify").status_code == 403
        mails = []
        monkeypatch.setattr("server.main.send_mail", lambda *args: mails.append(args) or True)
        assert sender.post(path + "/notify").json()["mail_state"] == "sent"
        assert sender.post(path + "/notify").status_code == 200 and len(mails) == 1
        assert "student@example.com" not in mails[0][2]
        accepted = host.post(path + "/respond",json={"action":"accepted"}).json()
        assert accepted["peer_email"] == "student@example.com"
        assert sender.get("/api/talk/mine").json()["exchanges"][0]["peer_email"] == "mentor@example.com"
        assert host.post(path + "/respond",json={"action":"declined"}).status_code == 409
        assert sender.put(path + "/note",json={"completed":True,"next_step":"复盘一次实验"}).json()["next_step"] == "复盘一次实验"
        assert host.get("/api/talk/mine").json()["exchanges"][0]["next_step"] == ""
        assert not host.get("/api/talk/mine").json()["exchanges"][0]["completed"]
        for action, question in [("written","想了解访谈之后的需求评审"),("declined","可以讨论实验设计吗")]:
            entry = sender.post("/api/talk/invites",json={**payload,"question":question}).json()
            reply = host.post(f"/api/talk/invites/{entry['id']}/respond",json={"action":action,"answer":"会先梳理访谈结论"}).json()
            assert reply["status"] == action and "peer_email" not in reply
        host.put("/api/talk/topic", json={"publish":False,"topic":""})
        assert sender.get("/api/talk/topics").json()["topics"] == []
        assert sender.post("/api/talk/invites",json=payload).status_code == 403


def test_shared_question_anonymous_scope_revoke_and_deletion(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    with client, extra_client() as friend, extra_client() as guest:
        login_verified(client, "seeker@example.com")
        with db.connect() as conn:
            conn.execute("""INSERT INTO jobs(id,source,company,title,location,category,remote,url,description,updated_at,checked_at,active) VALUES('demo:1','demo','企业','数据分析实习','深圳','数据',0,
                'https://example.com','JD','2026-12-01','2026-12-01',1)""")
        request = dict(question="做数据分析会参与访谈吗？",job_id="demo:1")
        qid = client.post("/api/talk/questions",json=request).json()["id"]
        assert client.post("/api/talk/questions",json=request).json()["id"] == qid
        assert client.get("/api/talk/mine").json()["questions"][0]["share_key"] is None
        key = client.post(f"/api/talk/questions/{qid}/share").json()["key"]
        path = "/api/talk/shared/" + key
        public = guest.get(path).json()
        assert set(public) == {"question","job"} and public["job"]["title"] == "数据分析实习"
        assert guest.post(path + "/answer",json={"answer":"做过访谈。"}).status_code == 401
        login_verified(friend,"friend@example.com")
        result = friend.post(path + "/answer",json={"answer":"每周参与一次用户访谈。"}).json()
        assert result["status"] == "written" and "peer_email" not in result
        assert friend.post(path + "/answer",json={"answer":"每周参与一次用户访谈。"}).json()["id"] == result["id"]
        assert client.get("/api/talk/mine").json()["exchanges"][0]["answer"] == "每周参与一次用户访谈。"
        assert friend.delete(f"/api/talk/questions/{qid}").status_code == 404
        assert client.delete(f"/api/talk/questions/{qid}").status_code == 200
        assert guest.get(path).status_code == 404
        assert client.get("/api/talk/mine").json()["exchanges"][0]["question"] == request["question"]
        assert friend.delete("/api/me").status_code == 200
        assert not client.get("/api/talk/mine").json()["exchanges"]


def test_live_evidence_and_opt_in_membership(tmp_path, monkeypatch):
    sender, db = make_client(tmp_path, monkeypatch)
    freeze_clock(monkeypatch, 10)
    with sender, extra_client() as host, extra_client() as newcomer:
        sid = login_verified(sender, "learner@example.com")["user"]["id"]
        hid = login_verified(host, "host@example.com")["user"]["id"]
        login_verified(newcomer, "newcomer@example.com")
        sender.post("/api/me/onboard", json={"looking_for":"想学供应链管理","content_confirmed":True})
        host.post("/api/me/onboard", json={"experience":"做过供应链管理","content_confirmed":True})
        assert newcomer.patch("/api/me", json={"experience":"未确认资料"}).status_code == 400
        changed = host.patch("/api/me", json={"city":"深圳"}).json()["user"]
        assert changed["city"] == "深圳" and changed["experience"] == "做过供应链管理"
        assert newcomer.get(f"/api/members/{hid}").status_code == 404
        assert newcomer.get("/api/members").json()["members"] == []
        assert sender.post("/api/matches/early").json()["matches"][0]["person"]["id"] == hid
        with db.connect() as conn:
            conn.execute("UPDATE matches SET can_share='历史技能',reason='旧版同岗位推荐' WHERE user_id=?", (sid,))
        card = sender.get("/api/matches").json()["matches"][0]
        assert card["can_share"] == "做过供应链管理" and "旧版" not in card["reason"]
        host.post("/api/me/onboard", json={"experience":"我做过舞美灯光","content_confirmed":True,"ask_scope":"pool"})
        assert newcomer.get("/api/members", params={"question":"舞美灯光"}).json()["members"][0]["id"] == hid
        assert sender.get("/api/matches").json()["matches"] == []
        host.post("/api/me/onboard", json={"experience":"我做过舞美灯光","content_confirmed":True})
        assert sender.post("/api/talk/invites", json={"recipient_id":hid,"question":"现在能聊吗"}).status_code == 403


def test_legacy_failed_contact_is_never_reported_as_sent(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    with client, extra_client() as peer:
        uid = login_verified(client, "old-one@example.com")["user"]["id"]
        pid = login_verified(peer, "old-two@example.com")["user"]["id"]
        with db.connect() as conn:
            conn.execute("INSERT INTO contacts(from_user_id,to_user_id,body,sent) VALUES(?,?,?,0)",(uid,pid,"以前的草稿"))
        db.init_db()
        db.init_db()
        rows = client.get("/api/talk/mine").json()["exchanges"]
        assert len(rows) == 1 and rows[0]["status"] == "historical" and rows[0]["mail_state"] == "failed"
        assert "peer_email" not in rows[0] and not client.get("/api/me").json()["unlock"]["email_sent"]
