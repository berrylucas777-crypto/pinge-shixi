"""Regressions for matching the two sides of a tag-only profile."""
from test_api import extra_client, freeze_clock, login_verified, make_client
from test_jobs import job, put


def onboard(client, **fields):
    response = client.post("/api/me/onboard", json={"content_confirmed": True, **fields})
    assert response.status_code == 200, response.text
    return response.json()["user"]


def test_tag_only_profiles_match_the_requested_person_and_keep_old_notes(tmp_path, monkeypatch):
    seeker, _ = make_client(tmp_path, monkeypatch)
    freeze_clock(monkeypatch, 10)
    with seeker, extra_client() as expert, extra_client() as different, extra_client() as question_only:
        login_verified(seeker, "tag-seeker@example.com")
        expert_id = login_verified(expert, "tag-expert@example.com")["user"]["id"]
        login_verified(different, "tag-different@example.com")
        login_verified(question_only, "tag-question@example.com")

        onboard(expert, tags=["研发", "B 端", "AI Agent"], ask_scope="pool")
        onboard(different, tags=["产品", "C 端", "AI Agent"], learn_tags=["用户研究"])
        onboard(question_only, learn_tags=["研发", "B 端", "AI Agent"])
        wanted = ["产品", "研发", "B 端", "AI Agent"]
        profile = onboard(seeker, tags=["用户研究"], learn_tags=wanted, target_mode="tags")
        assert profile["profile_complete"] and not profile["experience"] and not profile["looking_for"]
        assert seeker.get("/api/config").json()["pool"]["count"] == 4

        matches = seeker.post("/api/matches/early").json()["matches"]
        assert [row["person"]["id"] for row in matches] == [expert_id]
        assert set(matches[0]["shared_tags"]) == {"研发", "B 端", "AI Agent"}
        assert "AI Agent" in matches[0]["reason"] and "B 端" in matches[0]["can_share"]
        members = seeker.get("/api/members", params={"question": "Agent"}).json()["members"]
        assert expert_id in [person["id"] for person in members]
        question = {"recipient_id": expert_id, "question": "你的 Agent 项目怎么做评测？"}
        assert seeker.post("/api/talk/invites", json=question).status_code == 200

        # A project-specific invitation can use the selected skills alongside a note.
        put([job(91, title="AI Agent 研发实习生")])
        updated = expert.patch("/api/me", json={"experience": "协助复盘客户使用反馈"}).json()["user"]
        assert updated["tags"] == ["研发", "B 端", "AI Agent"]
        people = different.get("/api/talk/jobs/bytedance:91/people", params={"purpose": "consult"}).json()["people"]
        proof = next(person["evidence"] for person in people if person["id"] == expert_id)
        assert "AI Agent" in proof and updated["experience"] in proof
        assert different.post("/api/talk/invites", json={**question, "job_id": "bytedance:91"}).status_code == 200

        # An older editor changing just the question keeps explicit preferences.
        profile = seeker.patch("/api/me", json={"looking_for": "想了解实际工作流程"}).json()["user"]
        assert profile["learn_tags"] == wanted
        profile = seeker.patch("/api/me", json={"target_mode": "open", "learn_tags": []}).json()["user"]
        assert profile["tags"] == ["用户研究"] and profile["looking_for"] == "想了解实际工作流程"
        assert seeker.get("/api/me").json()["user"]["target_mode"] == "open"


def test_open_matches_real_experience_and_prose_can_satisfy_tag_request(tmp_path, monkeypatch):
    viewer, _ = make_client(tmp_path, monkeypatch)
    freeze_clock(monkeypatch, 10)
    with viewer, extra_client() as mentor, extra_client() as open_peer:
        login_verified(viewer, "open-one@example.com")
        mentor_id = login_verified(mentor, "written-mentor@example.com")["user"]["id"]
        login_verified(open_peer, "open-two@example.com")
        for client in (viewer, open_peer):
            assert onboard(client, target_mode="open")["profile_complete"]
        assert viewer.post("/api/matches/early").json()["matches"] == []

        onboard(mentor, experience="给企业客户开发过智能体，负责后端编排")
        matches = viewer.post("/api/matches/early").json()["matches"]
        assert [row["person"]["id"] for row in matches] == [mentor_id]
        assert "都可以" in matches[0]["reason"] and matches[0]["shared_tags"] == []

        viewer.patch("/api/me", json={"learn_tags": ["研发", "B 端", "AI Agent"], "target_mode": "tags"})
        row = viewer.get("/api/matches").json()["matches"][0]
        assert row["person"]["id"] == mentor_id and "研发" in row["shared_tags"]
        mentor.patch("/api/me", json={"experience": "做过企业客户后台开发，未接触智能体"})
        assert viewer.get("/api/matches").json()["matches"] == []

        mentor.patch("/api/me", json={"experience": "给企业客户开发管理后台，想学智能体"})
        assert viewer.get("/api/matches").json()["matches"] == []
        mentor.patch("/api/me", json={"experience": "", "tags": ["前端", "B端", "智能体"]})
        matches = viewer.post("/api/matches/early").json()["matches"]
        assert [row["person"]["id"] for row in matches] == [mentor_id]

        assert viewer.patch("/api/me", json={"target_mode": "tags", "learn_tags": []}).status_code == 422
        assert viewer.patch("/api/me", json={"target_mode": "open", "learn_tags": ["研发"]}).status_code == 422
