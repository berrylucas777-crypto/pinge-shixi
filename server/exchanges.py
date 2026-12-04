"""One-to-one questions. Public topics are voluntary, invitations and notes are private."""
import secrets
import time
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .db import connect
from . import partners
from .matching import score_pair
from .intent import topic_overlap


class Topic(BaseModel):
    topic: str = Field(max_length=120)
    publish: bool = False


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=600)
    job_id: Optional[str] = Field(default=None, max_length=200)


class Invite(Question):
    recipient_id: int
    purpose: Literal["consult", "prepare", "offer"] = "consult"
    allow_email: bool = False


class Decision(BaseModel):
    action: Literal["chatting", "accepted", "written", "declined"]
    answer: str = Field(default="", max_length=1600)


class Note(BaseModel):
    next_step: str = Field(default="", max_length=500)
    completed: bool = False


class Answer(BaseModel):
    answer: str = Field(min_length=2, max_length=1600)


def _job(conn, job_id):
    if not job_id:
        return None
    row = conn.execute("SELECT id,title,company,category FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "这个岗位已移除，可从找搭子重新提问")
    return dict(row)


def _question(body):
    text = body.question.strip()
    if len(text) < 2:
        raise HTTPException(422, "写下你想问的具体问题")
    return text


def _entry(conn, exchange_id, uid):
    row = conn.execute("SELECT * FROM exchanges WHERE id=? AND (sender_id=? OR recipient_id=?)",
                       (exchange_id, uid, uid)).fetchone()
    if not row:
        raise HTTPException(404, "未找到这次交流")
    return row


def _item(conn, row, uid):
    incoming = row["recipient_id"] == uid
    peer_id = row["sender_id"] if incoming else row["recipient_id"]
    peer = conn.execute("SELECT id,name,email FROM users WHERE id=?", (peer_id,)).fetchone()
    note = conn.execute("SELECT next_step,completed FROM exchange_notes WHERE exchange_id=? AND user_id=?",
                        (row["id"], uid)).fetchone()
    item = {k: row[k] for k in ("id", "question", "status", "answer", "mail_state", "created_at", "updated_at", "purpose")}
    item.update(incoming=incoming, peer_id=peer_id, peer_name=partners.display_name(peer), job=_job(conn, row["job_id"]),
                next_step=note["next_step"] if note else "", completed=bool(note and note["completed"]))
    item.update(allow_email=bool(row["allow_email"]), **partners.summarize(conn, row["id"], uid))
    # A written answer or an old outbound email never implies consent to share an address.
    if row["status"] == "accepted":
        item["peer_email"] = peer["email"]
    return item


def _notice(mail, to, subject, message):
    try:
        return bool(mail(to, subject, message))
    except Exception:
        return False


def _deliver(exchange_id, address, mail, app_url, attempt):
    sent = _notice(mail, address, "拼个实习 · 你收到一个搭子邀请",
                   f"有人想和你交流。到“我的搭子”查看邀请，可以同意站内聊、回复一次或婉拒。\n{app_url()}/?view=talks")
    with connect() as conn:
        conn.execute("UPDATE exchanges SET mail_state=? WHERE id=? AND mail_attempt=? AND mail_state='sending'",
                     ("sent" if sent else "failed", exchange_id, attempt))


def create_invite(user, body, mail, app_url, rate_limit):
    text = _question(body)
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if body.recipient_id == user["id"]:
            raise HTTPException(403, "请选择其他人")
        target = conn.execute("""SELECT u.*,t.topic AS has_topic FROM users u
            LEFT JOIN talk_topics t ON t.user_id=u.id WHERE u.id=? AND u.is_seed=0
            AND u.email NOT LIKE '%@pingo.local'""", (body.recipient_id,)).fetchone()
        if not target:
            raise HTTPException(404, "没有找到这位成员")
        match = conn.execute("SELECT 1 FROM matches WHERE user_id=? AND candidate_id=?",
                             (user["id"], body.recipient_id)).fetchone()
        open_pool = target["pool_status"] == "active" and target["ask_scope"] == "pool" and partners.member_project_evidence(dict(target))
        matched = target["ask_scope"] != "off" and match and score_pair(user, dict(target))["relevant"]
        job = partners.context_job(conn, body.job_id) if body.job_id else None
        if job and body.purpose == "prepare" and not job["active"]:
            raise HTTPException(409, "这个岗位已结束招聘")
        if body.purpose == "offer" and (job or not matched or score_pair(user, dict(target))["direction"] not in {"offer", "mutual"}):
            raise HTTPException(403, "仅能向匹配到且想请教相关经历的搭子发起分享")
        if body.purpose == "prepare" and not job:
            raise HTTPException(422, "请选择想一起准备的岗位")
        previous_recommendation = target["ask_scope"] != "off" and target["pool_status"] == "active" and score_pair(user, dict(target))["relevant"] and conn.execute(
            "SELECT 1 FROM person_relationships WHERE user_id=? AND target_kind='member' AND target_id=? AND recommended_at IS NOT NULL",
            (user["id"], body.recipient_id)).fetchone()
        allowed = target["has_topic"] or open_pool or matched or previous_recommendation
        if job:
            allowed = partners.signal_exists(conn, job["id"], body.recipient_id, body.purpose)
            if body.purpose == "consult":
                allowed = allowed or partners.experience_score(job["title"], target["has_topic"])[0] or (
                    open_pool and partners.experience_score(job["title"], open_pool)[0])
        if not allowed:
            raise HTTPException(403, "对方目前没有开放这个提问入口")
        old = conn.execute("""SELECT * FROM exchanges WHERE sender_id=? AND recipient_id=?
            AND status='pending'""", (user["id"], body.recipient_id)).fetchone()
        if old:
            if old["question"] != text or old["job_id"] != body.job_id or old["purpose"] != body.purpose:
                raise HTTPException(409, "你已有一个问题在等对方回复，可在“我的搭子”查看")
            return _item(conn, old, user["id"])
        recent_decline = conn.execute("""SELECT 1 FROM exchanges WHERE updated_at>datetime('now','-1 day') AND
            ((sender_id=? AND recipient_id=? AND status IN ('declined','closed')) OR
            (sender_id=? AND recipient_id=? AND status='closed'))""", (user["id"], body.recipient_id, body.recipient_id, user["id"])).fetchone()
        if recent_decline:
            raise HTTPException(409, "对方最近选择了暂不交流，请换位搭子")
        rate_limit(f"invite:{user['id']}", 10, 86400)
        attempt = time.time()
        eid = conn.execute("""INSERT INTO exchanges(sender_id,recipient_id,question,job_id,purpose,allow_email,mail_attempt)
            VALUES(?,?,?,?,?,?,?)""", (user["id"], body.recipient_id, text, body.job_id, body.purpose, int(body.allow_email), attempt)).lastrowid
    _deliver(eid, target["email"], mail, app_url, attempt)
    with connect() as conn:
        return _item(conn, _entry(conn, eid, user["id"]), user["id"])


def create_router(current_user, mail, app_url, rate_limit):
    router = APIRouter(prefix="/api/talk")

    @router.get("/topics")
    def topics(q: str = Query(default="", max_length=600), job_id: Optional[str] = None):
        with connect() as conn:
            job = _job(conn, job_id)
            rows = conn.execute("SELECT user_id,topic FROM talk_topics ORDER BY updated_at DESC,user_id DESC").fetchall()
        query = q.strip()
        ranked = []
        for row in rows:
            relevance, _ = topic_overlap(query, row["topic"])
            context, _ = topic_overlap(job["title"] + " " + job["category"], row["topic"]) if job else (0, [])
            if (query or job) and not (relevance or context):
                continue
            ranked.append((2 * relevance + context, dict(row)))
        ranked.sort(key=lambda item: item[0], reverse=True)
        return {"topics": [row for _, row in ranked[:30]], "job": job}

    @router.put("/topic")
    def edit_topic(body: Topic, user=Depends(current_user)):
        topic = body.topic.strip()
        with connect() as conn:
            if body.publish:
                if len(topic) < 2:
                    raise HTTPException(422, "写一句你做过、也愿意聊的事")
                conn.execute("""INSERT INTO talk_topics(user_id,topic) VALUES(?,?) ON CONFLICT(user_id)
                    DO UPDATE SET topic=excluded.topic,updated_at=CURRENT_TIMESTAMP""", (user["id"], topic))
            else:
                conn.execute("DELETE FROM talk_topics WHERE user_id=?", (user["id"],))
        return {"topic": topic if body.publish else ""}

    @router.get("/mine")
    def mine(user=Depends(current_user)):
        uid = user["id"]
        with connect() as conn:
            rows = conn.execute("""SELECT e.* FROM exchanges e WHERE sender_id=? OR recipient_id=? ORDER BY updated_at DESC,
                COALESCE((SELECT MAX(m.id) FROM exchange_messages m WHERE m.exchange_id=e.id),0) DESC,e.id DESC""",
                                (uid, uid)).fetchall()
            topic = conn.execute("SELECT topic FROM talk_topics WHERE user_id=?", (uid,)).fetchone()
            saved = conn.execute("SELECT * FROM talk_questions WHERE owner_id=? ORDER BY id DESC", (uid,)).fetchall()
            return {"exchanges": [_item(conn, row, uid) for row in rows],
                    "topic": topic["topic"] if topic else "", "job_intents": partners.owned_intents(conn, uid),
                    "questions": [{"id": r["id"], "question": r["question"], "job": _job(conn, r["job_id"]),
                                   "share_key": r["share_key"]} for r in saved]}

    @router.post("/invites")
    def invite(body: Invite, user=Depends(current_user)):
        return create_invite(user, body, mail, app_url, rate_limit)

    @router.get("/invites/{eid}")
    def one(eid: int, user=Depends(current_user)):
        with connect() as conn:
            return _item(conn, _entry(conn, eid, user["id"]), user["id"])

    @router.post("/invites/{eid}/notify")
    def retry_notice(eid: int, user=Depends(current_user)):
        now = time.time()
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = _entry(conn, eid, user["id"])
            if row["sender_id"] != user["id"] or row["status"] != "pending":
                raise HTTPException(403, "这次邀请无需重发")
            if row["mail_state"] == "sent" or (row["mail_state"] == "sending" and now - row["mail_attempt"] < 90):
                return _item(conn, row, user["id"])
            rate_limit(f"notice:{eid}", 3, 3600)
            conn.execute("UPDATE exchanges SET mail_state='sending',mail_attempt=? WHERE id=?", (now, eid))
            address = conn.execute("SELECT email FROM users WHERE id=?", (row["recipient_id"],)).fetchone()["email"]
        _deliver(eid, address, mail, app_url, now)
        with connect() as conn:
            return _item(conn, _entry(conn, eid, user["id"]), user["id"])

    @router.post("/invites/{eid}/respond")
    def respond(eid: int, body: Decision, user=Depends(current_user)):
        answer = body.answer.strip() if body.action == "written" else ""
        if body.action == "written" and not answer:
            raise HTTPException(422, "写下你想回复的内容")
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = _entry(conn, eid, user["id"])
            if row["recipient_id"] != user["id"]:
                raise HTTPException(403, "只有收到邀请的人可以回应")
            if body.action == "accepted" and not row["allow_email"]:
                raise HTTPException(409, "这份邀请仅用于站内交流")
            if row["status"] == body.action and row["answer"] == answer:
                return _item(conn, row, user["id"])
            if row["status"] != "pending":
                raise HTTPException(409, "这次邀请已经处理")
            conn.execute("UPDATE exchanges SET status=?,answer=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                         (body.action, answer, eid))
            partners.event(conn, eid, user["id"], {"chatting": "已同意站内聊天", "accepted": "已同意约聊并交换邮箱",
                "written": "已文字回复", "declined": "这次不方便"}[body.action])
            sender = conn.execute("SELECT email FROM users WHERE id=?", (row["sender_id"],)).fetchone()["email"]
            result = _item(conn, _entry(conn, eid, user["id"]), user["id"])
        _notice(mail, sender, "拼个实习 · 你的问题有了回应", f"在“我的搭子”查看对方的选择。\n{app_url()}/?view=talks")
        return result

    @router.put("/invites/{eid}/note")
    def note(eid: int, body: Note, user=Depends(current_user)):
        with connect() as conn:
            row = _entry(conn, eid, user["id"])
            if row["status"] not in {"chatting", "accepted", "written", "historical", "closed"}:
                raise HTTPException(409, "收到回复后可以记录下一步")
            conn.execute("""INSERT INTO exchange_notes VALUES(?,?,?,?) ON CONFLICT(exchange_id,user_id)
                DO UPDATE SET next_step=excluded.next_step,completed=excluded.completed""",
                         (eid, user["id"], body.next_step.strip(), int(body.completed)))
            return _item(conn, row, user["id"])

    @router.post("/questions")
    def save_question(body: Question, user=Depends(current_user)):
        text = _question(body)
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            _job(conn, body.job_id)
            old = conn.execute("SELECT id FROM talk_questions WHERE owner_id=? AND question=? AND job_id IS ?",
                               (user["id"], text, body.job_id)).fetchone()
            if old:
                return {"id": old["id"]}
            rate_limit(f"question:{user['id']}", 30, 86400)
            qid = conn.execute("INSERT INTO talk_questions(owner_id,question,job_id) VALUES(?,?,?)",
                               (user["id"], text, body.job_id)).lastrowid
            return {"id": qid}

    @router.post("/questions/{qid}/share")
    def share(qid: int, user=Depends(current_user)):
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT share_key FROM talk_questions WHERE id=? AND owner_id=?", (qid, user["id"])).fetchone()
            if not row:
                raise HTTPException(404, "未找到这个问题")
            key = row["share_key"] or secrets.token_urlsafe(24)
            conn.execute("UPDATE talk_questions SET share_key=? WHERE id=?", (key, qid))
            return {"key": key}

    @router.delete("/questions/{qid}")
    def remove(qid: int, user=Depends(current_user)):
        with connect() as conn:
            if not conn.execute("DELETE FROM talk_questions WHERE id=? AND owner_id=?", (qid, user["id"])).rowcount:
                raise HTTPException(404, "未找到这个问题")
        return {"ok": True}

    def shared_row(conn, key):
        row = conn.execute("SELECT * FROM talk_questions WHERE share_key=?", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "问题分享链接已失效")
        return row

    @router.get("/shared/{key}")
    def read_shared(key: str):
        with connect() as conn:
            row = shared_row(conn, key)
            return {"question": row["question"], "job": _job(conn, row["job_id"])}

    @router.post("/shared/{key}/answer")
    def answer_shared(key: str, body: Answer, user=Depends(current_user)):
        answer = body.answer.strip()
        if len(answer) < 2:
            raise HTTPException(422, "请写下你的回答")
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            question = shared_row(conn, key)
            if question["owner_id"] == user["id"]:
                raise HTTPException(400, "这是你分享给朋友的问题")
            existing = conn.execute("SELECT * FROM exchanges WHERE question_id=? AND recipient_id=?",
                                    (question["id"], user["id"])).fetchone()
            if existing:
                return _item(conn, existing, user["id"])
            rate_limit(f"shared-answer:{user['id']}", 15, 86400)
            eid = conn.execute("""INSERT INTO exchanges(sender_id,recipient_id,question,job_id,question_id,status,answer,mail_state)
                VALUES(?,?,?,?,?,'written',?,'none')""", (question["owner_id"], user["id"], question["question"],
                                                          question["job_id"], question["id"], answer)).lastrowid
            sender = conn.execute("SELECT email FROM users WHERE id=?", (question["owner_id"],)).fetchone()["email"]
            result = _item(conn, _entry(conn, eid, user["id"]), user["id"])
            partners.event(conn, eid, user["id"], "已文字回复")
        _notice(mail, sender, "拼个实习 · 朋友回答了你的问题", f"在“我的搭子”查看回复。\n{app_url()}/?view=talks")
        return result

    partners.mount(router, current_user, rate_limit, _entry)
    return router
