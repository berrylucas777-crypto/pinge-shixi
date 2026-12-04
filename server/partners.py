"""Job-scoped opt-in discovery and participant-only conversation history."""
import re
from typing import Literal, Optional

from fastapi import Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import community
from . import plaza
from .db import connect
from .intent import topic_overlap
from .project_tags import tag_list

Purpose = Literal["consult", "prepare"]
OPEN = {"chatting", "accepted"}


def display_name(row):
    name = (row["name"] or "").strip()
    local = row["email"].partition("@")[0].casefold()
    # Both the full email local part and the old 20-character default are private.
    if name and name != "同学" and "@" not in name and name.casefold() not in {local, local[:20]}:
        return name
    return plaza.anonymous_name(row["id"])


class Signal(BaseModel):
    active: bool


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1600)
    client_id: str = Field(min_length=8, max_length=80)


class Receipt(BaseModel):
    through: int = Field(ge=1)


def event(conn, eid, uid, text):
    conn.execute("INSERT INTO exchange_messages(exchange_id,sender_id,kind,body) VALUES(?,?,'event',?)",
                 (eid, uid, text))


def message_view(row, uid):
    return {"id": row["id"], "mine": row["sender_id"] == uid, "kind": row["kind"],
            "text": row["body"], "created_at": row["created_at"]}


def summarize(conn, eid, uid):
    last = conn.execute("SELECT * FROM exchange_messages WHERE exchange_id=? ORDER BY id DESC LIMIT 1", (eid,)).fetchone()
    unread = conn.execute("""SELECT COUNT(*) FROM exchange_messages WHERE exchange_id=? AND sender_id!=? AND id>
        COALESCE((SELECT last_read_id FROM exchange_reads WHERE exchange_id=? AND user_id=?),0)""",
                          (eid, uid, eid, uid)).fetchone()[0]
    return {"last_message": message_view(last, uid) if last else None, "unread": unread}


def signal_exists(conn, job_id, uid, purpose):
    return bool(conn.execute("SELECT 1 FROM job_partner_intents WHERE job_id=? AND user_id=? AND purpose=?",
                             (job_id, uid, purpose)).fetchone())


# A job type or a shared word like “intern” on its own is not subject expertise.
_GENERIC = re.compile(r"\b(?:intern(?:ship)?|senior|junior|engineer|graduate|campus|bytedance|the|and|for)\b|"
                      r"字节跳动|实习生?|校招|社招|工程师|高级|经理|招聘", re.I)


def member_project_evidence(person):
    note = person.get("experience") or ""
    extra = [tag for tag in tag_list(person.get("tags")) if tag not in note]
    return " · ".join(part for part in (note, "、".join(extra)) if part)


def experience_score(title, text):
    return topic_overlap(_GENERIC.sub(" ", title), _GENERIC.sub(" ", text or ""))


def context_job(conn, job_id):
    row = conn.execute("SELECT id,title,company,category,active FROM jobs WHERE source='bytedance' AND id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "这个岗位未开放搭子匹配")
    return dict(row)


def owned_intents(conn, uid):
    rows = conn.execute("""SELECT i.job_id,i.purpose,j.title FROM job_partner_intents i
        JOIN jobs j ON j.id=i.job_id WHERE i.user_id=? ORDER BY i.created_at DESC,i.job_id,i.purpose""", (uid,))
    return [dict(r) for r in rows]


def job_people(conn, job, purpose, uid, label):
    # Only explicit per-job signals, publicly offered topics, or experiences shared with members.
    # Anonymous job notes and private job trackers are deliberately outside this query.
    joined = bool(uid and signal_exists(conn, job["id"], uid, purpose))
    if purpose == "prepare" and not job["active"]:
        return {"people": [], "total": 0, "joined": joined, "purpose": purpose, "accepting": False}
    rows = conn.execute("""SELECT u.id,u.name,u.email,u.experience,u.tags,u.pool_status,u.ask_scope,t.topic,
        i.user_id IS NOT NULL AS opted FROM users u
        LEFT JOIN talk_topics t ON t.user_id=u.id LEFT JOIN job_partner_intents i
        ON i.user_id=u.id AND i.job_id=? AND i.purpose=?
        WHERE u.id!=? AND u.is_seed=0 AND u.email NOT LIKE '%@pingo.local'
        AND (i.user_id IS NOT NULL OR (?='consult' AND (t.user_id IS NOT NULL
          OR (?!=0 AND u.pool_status='active' AND u.ask_scope='pool' AND (u.experience!='' OR u.tags!='[]')))))
        ORDER BY u.id""", (job["id"], purpose, uid, purpose, uid))
    ranked = []
    for row in rows:
        topic = row["topic"] or ""
        member = member_project_evidence(dict(row)) if uid and row["pool_status"] == "active" and row["ask_scope"] == "pool" else ""
        ts, tt = experience_score(job["title"], topic) if purpose == "consult" else (0, [])
        ms, mt = experience_score(job["title"], member) if purpose == "consult" else (0, [])
        if not (row["opted"] or ts or ms):
            continue
        use_member = ms > ts
        proof = (member if use_member else topic) if max(ts, ms) else ""
        reason = ("也想准备这个岗位" if purpose == "prepare" else "本人愿意分享相关项目") if row["opted"] else (
            "成员开放的项目经历" if use_member else "本人公开的相关话题")
        ranked.append(((int(row["opted"]), max(ts, ms)), {
            "id": row["id"], "name": label(row) if row["opted"] or use_member else "话题分享者",
            "reason": reason, "evidence": proof, "tags": mt if use_member else tt}))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return {"people": [p for _, p in ranked[:30]], "total": len(ranked),
            "joined": joined, "purpose": purpose, "accepting": True}


def mount(router, current_user, rate_limit, entry):
    def optional_user(request: Request, authorization: Optional[str] = Header(default=None)):
        try:
            return current_user(request, authorization)
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
            return None

    @router.get("/plaza")
    def plaza_people(q: str = Query(default="", max_length=600),
                     before: Optional[int] = Query(default=None, ge=1, le=9223372036854775807),
                     limit: int = Query(default=12, ge=1, le=36),
                     job_id: Optional[str] = Query(default=None, max_length=200), user=Depends(optional_user)):
        with connect() as conn:
            title = context_job(conn, job_id)["title"] if job_id else ""
            # A card reached from a saved job question must also accept that job's invitation.
            accepts_job = (lambda topic, evidence: experience_score(title, topic)[0] or
                           experience_score(title, evidence)[0]) if title else None
            uid = user["id"] if user else 0
            result = plaza.browse(conn, uid, display_name, before, limit, q.strip(), accepts_job)
            if before is None and not job_id:
                result["featured"] = community.edition(conn, q, uid)
                result["archive"] = community.archive(conn, q)
                if not q.strip():
                    result["discussion_topics"] = [{"label": tag, "count": n} for tag, n in community.TOPICS]
            return result

    @router.get("/jobs/{job_id}/people")
    def candidates(job_id: str, purpose: Purpose = "consult", user=Depends(optional_user)):
        with connect() as conn:
            return job_people(conn, context_job(conn, job_id), purpose, user["id"] if user else 0, display_name)

    @router.put("/jobs/{job_id}/people/{purpose}")
    def signal(job_id: str, purpose: Purpose, body: Signal, user=Depends(current_user)):
        with connect() as conn:
            job = context_job(conn, job_id)
            if body.active and purpose == "prepare" and not job["active"]:
                raise HTTPException(409, "这个岗位已结束招聘，不能再报名一起准备")
            key = job_id, user["id"], purpose
            if body.active and not signal_exists(conn, *key):
                rate_limit("job-intent:" + str(user["id"]), 60, 3600)
                conn.execute("INSERT OR IGNORE INTO job_partner_intents(job_id,user_id,purpose) VALUES(?,?,?)", key)
            elif not body.active:
                conn.execute("DELETE FROM job_partner_intents WHERE job_id=? AND user_id=? AND purpose=?", key)
            return {"joined": body.active}

    @router.get("/activity")
    def activity(user=Depends(current_user)):
        uid = user["id"]
        with connect() as conn:
            row = conn.execute("""WITH mine AS (SELECT id FROM exchanges WHERE sender_id=? OR recipient_id=?)
              SELECT COUNT(*) AS threads,MAX(id) AS last_invite,
              (SELECT MAX(id) FROM exchange_messages WHERE exchange_id IN mine) AS last_message,
              (SELECT SUM(last_read_id) FROM exchange_reads WHERE user_id=?) AS read_cursor FROM mine""",
                               (uid, uid, uid)).fetchone()
            result=dict(row)
            result["people"]=dict(conn.execute("""SELECT COUNT(*) AS total,SUM(interested) AS interests,
                MAX(updated_at) AS updated,MAX(recommended_at) AS recommended FROM person_relationships WHERE user_id=?""",(uid,)).fetchone())
            result["contact_requests"]=dict(conn.execute("""SELECT COUNT(*) AS total,MAX(updated_at) AS updated,
                SUM(CASE status WHEN 'provided' THEN 3 WHEN 'unavailable' THEN 2 WHEN 'cancelled' THEN 1 ELSE 0 END) AS state
                FROM person_contact_requests WHERE user_id=?""",(uid,)).fetchone())
            return result

    @router.get("/invites/{eid}/messages")
    def history(eid: int, before: Optional[int] = Query(None, ge=1),
                after: Optional[int] = Query(None, ge=0), user=Depends(current_user)):
        with connect() as conn:
            row = entry(conn, eid, user["id"])
            if after is not None:
                if before is not None:
                    raise HTTPException(422, "请选择一个翻页方向")
                records = conn.execute("""SELECT * FROM exchange_messages WHERE exchange_id=? AND id>?
                    ORDER BY id LIMIT 51""", (eid, after)).fetchall()
                return {"messages": [message_view(r, user["id"]) for r in records[:50]],
                        "has_newer": len(records) > 50, "status": row["status"]}
            records = conn.execute("""SELECT * FROM exchange_messages WHERE exchange_id=? AND id<?
                ORDER BY id DESC LIMIT 51""", (eid, before or 2**63-1)).fetchall()
            return {"messages": [message_view(r, user["id"]) for r in reversed(records[:50])],
                    "has_older": len(records) > 50, "status": row["status"]}

    @router.post("/invites/{eid}/messages")
    def send(eid: int, body: Message, user=Depends(current_user)):
        uid, text = user["id"], body.text.strip()
        if not text:
            raise HTTPException(422, "消息不能为空")
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = entry(conn, eid, uid)
            if row["status"] not in OPEN:
                raise HTTPException(409, "双方开启站内聊天后才能发送消息")
            old = conn.execute("SELECT * FROM exchange_messages WHERE exchange_id=? AND sender_id=? AND client_id=?",
                               (eid, uid, body.client_id)).fetchone()
            if old:
                if old["body"] != text:
                    raise HTTPException(409, "消息已发送，请刷新后查看")
                return message_view(old, uid)
            rate_limit("chat:" + str(uid), 40, 60)
            mid = conn.execute("INSERT INTO exchange_messages(exchange_id,sender_id,body,client_id) VALUES(?,?,?,?)",
                               (eid, uid, text, body.client_id)).lastrowid
            conn.execute("UPDATE exchanges SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (eid,))
            return message_view(conn.execute("SELECT * FROM exchange_messages WHERE id=?", (mid,)).fetchone(), uid)

    @router.put("/invites/{eid}/read")
    def read(eid: int, body: Receipt, user=Depends(current_user)):
        with connect() as conn:
            entry(conn, eid, user["id"])
            if not conn.execute("SELECT 1 FROM exchange_messages WHERE exchange_id=? AND id=?", (eid, body.through)).fetchone():
                raise HTTPException(422, "这条消息不属于当前对话")
            conn.execute("""INSERT INTO exchange_reads VALUES(?,?,?) ON CONFLICT(exchange_id,user_id)
                DO UPDATE SET last_read_id=MAX(last_read_id,excluded.last_read_id)""", (eid, user["id"], body.through))
        return {"ok": True}

    @router.post("/invites/{eid}/end")
    def end(eid: int, user=Depends(current_user)):
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = entry(conn, eid, user["id"])
            if row["status"] == "closed":
                return {"status": "closed"}
            if row["status"] not in OPEN:
                raise HTTPException(409, "当前没有进行中的聊天")
            conn.execute("UPDATE exchanges SET status='closed',updated_at=CURRENT_TIMESTAMP WHERE id=?", (eid,))
            event(conn, eid, user["id"], "已结束这次聊天")
        return {"status": "closed"}
