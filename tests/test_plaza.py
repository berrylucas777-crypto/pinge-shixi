"""A card has a person, an invitation path and an explicitly chosen audience."""
from test_api import extra_client, freeze_clock, login_verified, make_client

PLAZA = "/api/talk/plaza"


def page(client, **params):
    response = client.get(PLAZA, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_plaza_consent_and_no_questionnaire_to_read_or_invite(tmp_path, monkeypatch):
    host, _ = make_client(tmp_path, monkeypatch)
    freeze_clock(monkeypatch, 10)
    with host, extra_client() as guest, extra_client() as member:
        hid = login_verified(host, "hidden.address@example.com")["user"]["id"]
        login_verified(member, "member@example.com")
        assert host.post("/api/me/onboard", json=dict(experience="做过供应链访谈", tags=["B 端"],
                         looking_for="想学冷门私有技术", content_confirmed=True)).is_success
        assert host.patch("/api/me", json=dict(name="私有昵称", school="私人学校")).is_success
        assert page(guest)["people"] == page(member)["people"] == []
        topic = "做过 SQL 留存分析，可以聊指标口径"
        assert host.put("/api/talk/topic", json=dict(publish=True, topic=topic)).is_success
        public = page(guest, q="sql")["people"][0]
        assert public["id"] == hid and public["topic"] == topic and "SQL" in public["tags"]
        assert public["scope"] == "public" and public["experience"] == "" and public["name"].startswith("搭子 ")
        assert page(host)["people"] == []
        invite = dict(recipient_id=hid, question="你怎么给 SQL 留存指标定口径？")
        assert guest.post("/api/talk/invites", json=invite).status_code == 401
        assert not member.get("/api/me").json()["user"]["profile_complete"]
        assert member.post("/api/talk/invites", json=invite).json()["status"] == "pending"
        assert host.patch("/api/me", json={"ask_scope":"pool"}).is_success
        rows = page(member)["people"]
        assert len(rows) == 1 and rows[0]["scope"] == "members" and rows[0]["name"] == "私有昵称"
        assert rows[0]["topic"] == topic and rows[0]["experience"] == "做过供应链访谈" and "B 端" in rows[0]["tags"]
        assert page(guest)["people"] == [public]
        assert page(member,q="ToB")["people"] == rows and not page(guest,q="B端")["people"]
        assert not page(guest,q="供应链")["people"] and page(member,q="供应链")["people"] == rows
        for private in ("私有昵称","供应链","B 端","私人学校","冷门私有技术","hidden.address"):
            assert private not in str(public)
        assert not any(private in str(rows) for private in ("hidden.address","私人学校","冷门私有技术"))
        host.put("/api/talk/topic", json=dict(publish=False, topic=""))
        assert page(guest)["people"] == [] and page(member)["people"][0]["topic"] == ""
        host.patch("/api/me", json={"ask_scope":"off"})
        assert page(member)["people"] == []


def test_plaza_keyset_paging_filters_and_project_tags_without_writing(tmp_path, monkeypatch):
    member, db = make_client(tmp_path, monkeypatch)
    with member, extra_client() as guest:
        login_verified(member, "reader@example.com")
        def insert(conn, alias, *, email=None, tags="[]", scope="matches", status="active", seed=0, topic="", want=""):
            uid = conn.execute("""INSERT INTO users(email,referral_code,name,tags,ask_scope,pool_status,is_seed,looking_for)
                                VALUES(?,?,?,?,?,?,?,?)""",(email or alias+"@example.com", alias, alias, tags,
                                scope, status, seed, want)).lastrowid
            if topic:
                conn.execute("INSERT INTO talk_topics(user_id,topic) VALUES(?,?)",(uid, topic))
            return uid
        with db.connect() as c:
            tag_id = insert(c,"tag-only",tags='["AI Agent","SQL"]',scope="pool")
            insert(c,"private", tags='["AI Agent"]')
            insert(c,"paused",tags='["AI Agent"]',scope="pool",status="paused")
            insert(c,"seed",topic="检索经验",seed=1)
            insert(c,"local",topic="检索经验",email="demo@pingo.local")
            insert(c,"ask-only",scope="pool",want="我想学检索")
            ids = [insert(c,"public"+str(i),topic="亲手评估了检索结果") for i in range(5)]
            insert(c,"unrelated",topic="做过线下赛事转播")
        assert page(guest,q="SQL")["people"] == []
        assert [r["id"] for r in page(member,q="SQL")["people"]] == [tag_id]
        a = page(guest,limit=2,q="检索")
        assert [r["id"] for r in a["people"]] == ids[-1:-3:-1]
        with db.connect() as c:
            insert(c,"newer",topic="做过检索")
            c.execute("DELETE FROM talk_topics WHERE user_id=?",(ids[2],))
        b = page(guest,limit=2,q="检索",before=a["next_before"])
        assert [r["id"] for r in b["people"]] == ids[1::-1] and b["next_before"] is None
        assert member.get(PLAZA+"?before=0").status_code == 422
        assert guest.get(PLAZA+"?limit=300").status_code == 422
        assert page(member, before=tag_id)["people"] == []
