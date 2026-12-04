"""The guest may know whether matching worked, while all profile details stay authenticated."""
from test_api import extra_client, freeze_clock, login_verified, make_client

PREVIEW = "/api/matches/preview"
CLAIM = "/api/matches/claim"
DRAFT = {"tags":["运营"], "learn_tags":["AI Agent","B 端"], "target_mode":"tags"}


def test_anonymous_preview_is_count_only_read_only_and_uses_real_directional_matches(tmp_path, monkeypatch):
    guest, db = make_client(tmp_path, monkeypatch)
    freeze_clock(monkeypatch, 10)
    with guest, extra_client() as person:
        assert guest.post(PREVIEW,json=DRAFT).json() == {"count":0}
        hid = login_verified(person, "private@example.com")["user"]["id"]
        person.post("/api/me/onboard", json={"tags":["AI Agent","B 端"], "content_confirmed":True, "experience":"只给成员看的项目"})
        with db.connect() as conn:
            for num, (scope, paused, seed, email) in enumerate([
                ("off","active",0,"off@example.com"),("pool","paused",0,"paused@example.com"),
                ("pool","active",1,"seed@example.com"),("pool","active",0,"test@pingo.local")]):
                conn.execute("""INSERT INTO users(email,name,referral_code,tags,ask_scope,pool_status,is_seed)
                     VALUES(?,'隐藏昵称',?,'["AI Agent","B 端"]',?,?,?)""",(email, f"p{num}", scope, paused, seed))
        def totals():
            with db.connect() as conn:
                return [conn.execute("SELECT COUNT(*) FROM "+tbl).fetchone()[0] for tbl in
                        ("users","sessions","matches","match_slots","exchanges","member_views","login_codes")]
        before = totals()
        external_calls = []
        monkeypatch.setattr("server.jev.configured", lambda: True)
        monkeypatch.setattr("server.jev.ask", lambda *a,**k: external_calls.append(True))
        assert guest.post(PREVIEW,json=DRAFT).json() == {"count":1}
        r = guest.post(PREVIEW,json={"looking_for":"想问 AI Agent 项目"})
        assert r.json()=={"count":1} and r.headers["cache-control"] == "no-store"
        assert guest.post(PREVIEW,json={**DRAFT,"learn_tags":["供应链"]}).json()=={"count":0}
        assert guest.get("/api/me").status_code == guest.get("/api/matches").status_code == 401
        assert guest.get(f"/api/members/{hid}").status_code == guest.post(CLAIM,json=DRAFT).status_code == 401
        assert totals()==before and not external_calls
        assert guest.post(PREVIEW,json={}).status_code == 400
        assert guest.post(PREVIEW,json={"target_mode":"open","learn_tags":["SQL"]}).status_code == 422


def test_claim_rechecks_visibility_saves_only_on_consent_and_preserves_existing_profiles(tmp_path, monkeypatch):
    viewer, db = make_client(tmp_path, monkeypatch)
    freeze_clock(monkeypatch, 10)
    data = {**DRAFT,"content_confirmed":True}
    with viewer, extra_client() as person:
        hid = login_verified(person, "mentor@example.com")["user"]["id"]
        person.post("/api/me/onboard",json={"tags":["AI Agent","B 端"],"content_confirmed":True})
        assert viewer.post(PREVIEW,json=data).json() == {"count":1}
        uid = login_verified(viewer, "new@example.com")["user"]["id"]
        assert viewer.post(CLAIM,json=DRAFT).status_code==400
        person.patch("/api/me",json={"ask_scope":"off"})
        assert viewer.post(CLAIM,json=data).json()=={"state":"empty"}
        assert not viewer.get("/api/me").json()["user"]["profile_complete"]
        person.patch("/api/me",json={"ask_scope":"matches"})
        assert viewer.post(CLAIM,json=data).json()["state"]=="saved"
        assert [m["person"]["id"] for m in viewer.get("/api/matches").json()["matches"]] == [hid]
        assert viewer.post("/api/talk/invites",json={"recipient_id":hid,"question":"做 B 端 Agent 时如何评测？"}).is_success
        viewer.patch("/api/me",json={"name":"不改我的昵称","city":"上海"})
        changed={**data,"learn_tags":["产品"]}
        assert viewer.post(CLAIM,json={**changed,"action":"join"}).json()=={"state":"existing"}
        assert viewer.get("/api/me").json()["user"]["learn_tags"]==DRAFT["learn_tags"]
        assert viewer.post(CLAIM,json={**changed,"action":"join","replace_existing":True}).json()["state"]=="saved"
        owner=viewer.get("/api/me").json()["user"]
        assert owner["name"]=="不改我的昵称" and owner["city"]=="上海" and owner["learn_tags"]==["产品"]
        with db.connect() as conn:
            conn.execute("UPDATE users SET pool_status='paused' WHERE id=?", (uid,))
        assert viewer.post(CLAIM,json=data).json()=={"state":"paused"}


def test_self_never_counts_as_a_claim_and_empty_preview_can_join_voluntarily(tmp_path, monkeypatch):
    guest,_=make_client(tmp_path,monkeypatch)
    freeze_clock(monkeypatch,10)
    with guest, extra_client() as owner:
        login_verified(owner,"same@example.com")
        a={**DRAFT,"tags":DRAFT["learn_tags"],"content_confirmed":True}
        owner.post("/api/me/onboard",json=a)
        assert guest.post(PREVIEW,json=a).json()=={"count":1}
        login_verified(guest,"same@example.com")
        assert guest.post(PREVIEW,json=a).json()=={"count":0}
        assert guest.post(CLAIM,json=a).json()=={"state":"empty"}
        assert guest.get("/api/matches").json()["matches"]==[]


def test_preview_dependencies_are_present_in_both_deployment_manifests():
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    for file in ("update.py", "push.py"):
        code = ast.parse((root / "deploy" / file).read_text())
        paths = next(ast.literal_eval(n.value) for n in code.body if isinstance(n, ast.Assign)
                     and any(isinstance(t,ast.Name) and t.id=="UPLOAD" for t in n.targets))
        assert {"server/plaza.py","assets/match-preview.js"} <= set(paths)
        assert all((root / p).is_file() for p in paths)


def test_guest_count_is_limited_to_one_recommendation_set(tmp_path, monkeypatch):
    guest,db=make_client(tmp_path,monkeypatch)
    with guest:
        with db.connect() as c:
            c.executemany("INSERT INTO users(email,name,referral_code,tags) VALUES(?,'成员',?,?)",
                          [(f"p{i}@example.com", f"card{i}", '["SQL"]') for i in range(8)])
        assert guest.post(PREVIEW,json={"target_mode":"open"}).json()=={"count":5}
