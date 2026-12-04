"""A member asks operations for this specific person's contact, without fake accounts."""
from typing import Literal
import re
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .db import connect
from . import community

CARDS = {card["id"]:card for card in community.ARCHIVE}
CARDS[0] = {"id":0,"name":community.AUTHOR,"positions":community.POSITIONS,
            "offer":"抖音社交产品与 Soul 群聊 AI 经历","seek":""}


def source(card_id):
    if card_id not in CARDS:
        raise HTTPException(404, "没有找到这位搭子")
    return CARDS[card_id]


def visible(conn, card_id):
    card = source(card_id)
    if conn.execute("SELECT 1 FROM hidden_archive_cards WHERE card_id=?", (card_id,)).fetchone():
        raise HTTPException(404, "这份资料已撤下")
    return card


def public_request(row):
    card = source(row["card_id"])
    return {k:row[k] for k in ("id","card_id","message","status","channel","contact","reply","created_at","updated_at")} | {
        "name":card["name"],"positions":card["positions"]}


def owned(conn, uid):
    return [public_request(r) for r in conn.execute(
        "SELECT * FROM person_contact_requests WHERE user_id=? ORDER BY updated_at DESC,id DESC LIMIT 100", (uid,))]


class RequestBody(BaseModel):
    message: str = Field(default="",max_length=400)


class ReviewBody(BaseModel):
    status: Literal["pending","provided","unavailable"]
    channel: Literal["","微信","邮箱","小红书","其他"] = ""
    contact: str = Field(default="",max_length=160)
    reply: str = Field(default="",max_length=400)
    consent_confirmed: bool = False


def create_router(current_user, data_admin, rate_limit):
    router = APIRouter()

    @router.get("/api/talk/contact-requests")
    def mine(user=Depends(current_user)):
        with connect() as conn:
            return {"requests":owned(conn,user["id"])}

    @router.post("/api/talk/archive/{card_id}/contact-request")
    def submit(card_id: int, body: RequestBody, user=Depends(current_user)):
        with connect() as conn:
            visible(conn,card_id)
            conn.execute("BEGIN IMMEDIATE")
            old = conn.execute("SELECT * FROM person_contact_requests WHERE card_id=? AND user_id=?",
                               (card_id,user["id"])).fetchone()
            if old and old["status"] != "cancelled":
                return {"request":public_request(old)}
            rate_limit(f"person-contact:{user['id']}", 8, 86400)
            conn.execute("""INSERT INTO person_contact_requests(user_id,card_id,message) VALUES(?,?,?)
                ON CONFLICT(user_id,card_id) DO UPDATE SET status='pending',message=excluded.message,
                contact='',channel='',reply='',updated_at=CURRENT_TIMESTAMP""",
                (user["id"],card_id,body.message.strip()))
            row = conn.execute("SELECT * FROM person_contact_requests WHERE card_id=? AND user_id=?",
                               (card_id,user["id"])).fetchone()
            return {"request":public_request(row)}

    @router.delete("/api/talk/contact-requests/{request_id}")
    def cancel(request_id: int, user=Depends(current_user)):
        with connect() as conn:
            changed = conn.execute("""UPDATE person_contact_requests SET status='cancelled',updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND user_id=? AND status='pending'""", (request_id,user["id"]))
            if not changed.rowcount:
                raise HTTPException(409,"申请已处理或不存在，请刷新查看")
        return {"ok":True}

    @router.get("/api/admin/person-contact-requests")
    def review(status: Literal["pending","provided","unavailable","all"]="pending", admin=Depends(data_admin)):
        with connect() as conn:
            rows=conn.execute("""SELECT r.*,u.email AS requester_email,u.name AS requester_name
                FROM person_contact_requests r JOIN users u ON u.id=r.user_id """ +
                ("WHERE r.status=? " if status != "all" else "") + "ORDER BY r.id DESC LIMIT 100",
                (status,) if status != "all" else ()).fetchall()
            return {"requests":[{**public_request(row), "requester_email":row["requester_email"],
                                 "requester_name":row["requester_name"]} for row in rows]}

    @router.patch("/api/admin/person-contact-requests/{request_id}")
    def respond(request_id: int, body: ReviewBody, admin=Depends(data_admin)):
        contact=body.contact.strip()
        if body.status=="provided" and (not body.consent_confirmed or not contact or not body.channel):
            raise HTTPException(400,"提供联系方式前，请确认本人同意向这位申请人分享，并填写渠道与号码")
        if body.status=="provided" and body.channel=="邮箱" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",contact):
            raise HTTPException(400,"邮箱格式不正确")
        with connect() as conn:
            changed=conn.execute("""UPDATE person_contact_requests SET status=?,channel=?,contact=?,reply=?,
                updated_at=CURRENT_TIMESTAMP WHERE id=? AND status!='cancelled'""",
                (body.status, body.channel if body.status=="provided" else "",
                 contact if body.status=="provided" else "", body.reply.strip(),request_id))
            if not changed.rowcount:
                raise HTTPException(409,"申请已撤回或不存在")
        return {"ok":True}
    return router
