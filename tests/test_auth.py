import importlib
import time

import pytest

from test_api import make_client, login_verified


def send(client, email="auth@example.com", **extra):
    return client.post("/api/auth/enter", json={"email": email, "accept_terms": True, **extra})


def verify(client, code="123456", email="auth@example.com"):
    return client.post("/api/auth/verify", json={"email": email, "code": code})


def test_verification_required_before_account_or_session_exists(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    main = importlib.import_module("server.main")
    mail = []
    monkeypatch.setattr(main, "send_mail", lambda *args, **kw: mail.append(args) or True)
    with client:
        response = send(client)
        assert response.json()["status"] == "code_sent"
        assert "set-cookie" not in response.headers and "token" not in response.json()
        assert client.get("/api/me").status_code == 401
        assert len(mail) == 1 and "123456" in mail[0][2]
        with db.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
            row = conn.execute("SELECT * FROM login_codes").fetchone()
            assert row["code"] != "123456" and len(row["code"]) == 64
        assert verify(client, "000000").status_code == 400
        verified = verify(client)
        assert verified.status_code == 200
        assert "HttpOnly" in verified.headers["set-cookie"]
        assert client.get("/api/me").json()["user"]["email"] == "auth@example.com"
        client.post("/api/auth/logout")
        assert verify(client).status_code == 400


@pytest.mark.parametrize("existing", [False, True])
def test_missing_smtp_never_falls_back_to_login(tmp_path, monkeypatch, existing):
    client, db = make_client(tmp_path, monkeypatch)
    main = importlib.import_module("server.main")
    with client:
        if existing:
            login_verified(client, "auth@example.com")
            client.post("/api/auth/logout")
        monkeypatch.setattr(main, "email_configured", lambda: False)
        assert send(client).status_code == 503
        assert client.get("/api/me").status_code == 401
        with db.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == int(existing)
            assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM login_codes").fetchone()[0] == 0


def test_failed_delivery_does_not_create_account_or_usable_code(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    monkeypatch.setattr("server.main.send_mail", lambda *args, **kw: False)
    with client:
        assert send(client).status_code == 503
        assert verify(client).status_code == 400
        assert client.get("/api/me").status_code == 401
        with db.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM login_codes").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        monkeypatch.setattr("server.main.send_mail", lambda *args, **kw: True)
        assert send(client).status_code == 200
        assert verify(client).status_code == 200


def test_attempts_expiry_and_wrong_email_are_enforced(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    with client:
        assert send(client).status_code == 200
        assert verify(client, email="another@example.com").status_code == 400
        for attempt in range(1, 6):
            assert verify(client, "000000").status_code == 400
            with db.connect() as conn:
                assert conn.execute("SELECT attempts FROM login_codes").fetchone()[0] == attempt
        assert verify(client, "000000").status_code == 429
        assert verify(client).status_code == 400
        assert send(client).status_code == 200
        with db.connect() as conn:
            conn.execute("UPDATE login_codes SET expires_at=?", (time.time() - 1,))
        assert verify(client).status_code == 400
        assert client.get("/api/me").status_code == 401


def test_resend_cooldown_and_replacement_code(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    with client:
        assert send(client).status_code == 200
        blocked = send(client)
        assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0
        with db.connect() as conn:
            conn.execute("UPDATE login_codes SET sent_at=?", (time.time() - 61,))
        monkeypatch.setattr("server.main.secrets.randbelow", lambda n: 654321)
        assert send(client).status_code == 200
        assert verify(client).status_code == 400
        assert verify(client, "654321").status_code == 200


def test_invitation_only_attaches_after_verification(tmp_path, monkeypatch):
    client, db = make_client(tmp_path, monkeypatch)
    with client:
        host = login_verified(client, "host@example.com")["user"]
        client.post("/api/auth/logout")
        assert send(client, invite_code=host["referral_code"]).status_code == 200
        with db.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM users WHERE invited_by_user_id=?", (host["id"],)).fetchone()[0] == 0
        assert verify(client).status_code == 200
        with db.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM users WHERE invited_by_user_id=?", (host["id"],)).fetchone()[0] == 1


def test_guest_can_browse_but_private_actions_still_require_login(tmp_path, monkeypatch):
    client, _ = make_client(tmp_path, monkeypatch)
    with client:
        assert client.get("/").status_code == 200
        assert client.get("/api/jobs").status_code == 200
        for path in ("/api/jobs/mine", "/api/members", "/api/matches", "/api/me"):
            assert client.get(path).status_code == 401
        assert client.patch("/api/jobs/figma:1/action", json={"saved": True}).status_code == 401
        html = client.get("/").text
        assert '<dialog id="loginDialog"' in html
        assert 'id="loginView"' not in html
        assert 'id="communityGuest"' in html
