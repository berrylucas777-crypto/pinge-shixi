"""The private address book joins saved people, recommendations and conversations."""
import os
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from .db import connect
from . import community, community_contact
from .plaza import anonymous_name, identity
from .partners import display_name
from .project_tags import canonical_tags
from .matching import score_pair


def remember_recommendation(conn, uid, target_id, period):
    if target_id == uid:
        return
    conn.execute("""INSERT INTO person_relationships(user_id,target_kind,target_id,recommended_at,recommendation_period)
        VALUES(?,'member',?,CURRENT_TIMESTAMP,?) ON CONFLICT(user_id,target_kind,target_id) DO UPDATE SET
        recommended_at=CASE WHEN recommendation_period!=excluded.recommendation_period THEN CURRENT_TIMESTAMP ELSE recommended_at END,
        recommendation_period=excluded.recommendation_period""", (uid,target_id,period))


def author_id(conn):
    email=os.getenv('PLAZA_AUTHOR_EMAIL','').strip().lower()
    row=conn.execute("SELECT id FROM users WHERE email=? AND is_seed=0 AND email NOT LIKE '%@pingo.local'",(email,)).fetchone() if email else None
    return row[0] if row else None


def member(conn, uid, target_id):
    row=conn.execute("""SELECT u.*,t.topic FROM users u LEFT JOIN talk_topics t ON t.user_id=u.id
        WHERE u.id=? AND u.is_seed=0 AND u.email NOT LIKE '%@pingo.local'""",(target_id,)).fetchone()
    if not row or target_id==uid:
        return None
    matched=conn.execute("""SELECT 1 FROM matches WHERE user_id=? AND candidate_id=? UNION ALL
        SELECT 1 FROM person_relationships WHERE user_id=? AND target_kind='member' AND target_id=? AND recommended_at IS NOT NULL""",
        (uid,target_id,uid,target_id)).fetchone()
    pooled=row['pool_status']=='active' and row['ask_scope']=='pool' and (row['experience'].strip() or row['tags']!='[]')
    viewer=conn.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone() if matched else None
    relevant=bool(viewer and score_pair(dict(viewer),dict(row))["relevant"])
    personal=bool((matched and relevant and row['ask_scope']!='off' and row['pool_status']=='active') or pooled)
    public=bool((row['topic'] or '').strip())
    if not (public or personal):
        return None
    text=' '.join(filter(None,(row['topic'],row['experience'] if personal else '')))
    tags=canonical_tags(row['tags']) if personal else []
    return {'name':display_name(row) if personal else anonymous_name(target_id),'positions':identity(text),
            'experience':row['experience'] if personal else row['topic'], 'tags':tags,
            'topic':row['topic'] or '', 'scope':'members' if personal else 'public'}


def directory(conn, uid):
    rows={}
    aid=author_id(conn)
    def entry(kind,target_id):
        # The author's signed card and actual chat account represent one person.
        key=('member',aid) if kind=='archive' and target_id==0 and aid else (kind,target_id)
        if key==('member',uid):
            return None
        if key not in rows:
            rows[key]={'kind':key[0],'target_id':key[1],'key':key[0]+':'+str(key[1]),
                       'interested':False,'sources':[],'recommended_at':None,'sort_at':'',
                       'archive_id':0 if kind=='archive' and target_id==0 else None}
        return rows[key]
    def source(row,label):
        if row is not None and label not in row['sources']:
            row['sources'].append(label)
    for relation in conn.execute("SELECT * FROM person_relationships WHERE user_id=? AND (interested=1 OR recommended_at IS NOT NULL)",(uid,)):
        row=entry(relation['target_kind'],relation['target_id'])
        if row is None:continue
        row['interested'] = row['interested'] or bool(relation['interested'])
        if relation['interested']:source(row,'interest')
        if relation['recommended_at']:
            source(row,'recommendation')
            row['recommended_at']=max(row['recommended_at'] or '',relation['recommended_at'])
        row['sort_at']=max(row['sort_at'],relation['updated_at'],relation['recommended_at'] or '')
    for match in conn.execute("SELECT candidate_id FROM matches WHERE user_id=?",(uid,)):
        source(entry('member',match['candidate_id']),'recommendation')
    for chat in conn.execute("""SELECT id,sender_id,recipient_id,status,updated_at FROM exchanges
        WHERE sender_id=? OR recipient_id=? ORDER BY updated_at DESC,id DESC""",(uid,uid)):
        row=entry('member',chat['recipient_id'] if chat['sender_id']==uid else chat['sender_id'])
        if row is None:continue
        source(row,'chat')
        # Keep one primary entry per person while allowing access to older conversations.
        row.setdefault('exchange_ids',[]).append(chat['id'])
        if 'exchange_id' not in row or (row.get('chat_status') not in ('chatting','accepted','pending') and chat['status'] in ('chatting','accepted','pending')):
            row['exchange_id']=chat['id'];row['chat_status']=chat['status']
        row['sort_at']=max(row['sort_at'],chat['updated_at'])
    for request in community_contact.owned(conn,uid):
        if request['status']=='cancelled':continue
        row=entry('archive',request['card_id'])
        if row is None:continue
        source(row,'contact')
        row['request_id']=request['id'];row['contact_status']=request['status']
        row['archive_id']=request['card_id']
        row['sort_at']=max(row['sort_at'],request['updated_at'])
    for row in rows.values():
        if row['kind']=='member':
            person=member(conn,uid,row['target_id'])
            if person:
                row.update(person);row['available']=True;row['can_message']=True
            else:
                peer=conn.execute("SELECT id,name,email FROM users WHERE id=?",(row['target_id'],)).fetchone() if 'exchange_id' in row else None
                row.update(name=display_name(peer) if peer else '这位搭子已收起资料',positions=[],experience='',tags=[],available=False,can_message=False)
            if row['target_id']==aid and community.edition(conn,'',uid):
                signed=community.edition(conn,'',uid)
                row['name']=signed['name'];row['positions']=signed['positions'];row['archive_id']=0
                row['available']=True
        else:
            try:
                card=community_contact.visible(conn,row['target_id'])
                row.update(name=card['name'],positions=card['positions'],experience=card['offer'],tags=[],available=True,can_message=False)
                row['archive_id']=row['target_id'];row['profile']=card
            except HTTPException:
                row.update(name='这份资料已撤下',positions=[],experience='',tags=[],available=False,can_message=False)
    return sorted(rows.values(),key=lambda r:r['sort_at'],reverse=True)


class Interest(BaseModel):
    interested: bool


def create_router(current_user, rate_limit):
    router=APIRouter()

    @router.get('/api/talk/people')
    def people(user=Depends(current_user)):
        with connect() as conn:
            return {'people':directory(conn,user['id'])}

    @router.put('/api/talk/people/{kind}/{target_id}/interest')
    def interest(kind: Literal['member','archive'],target_id: int,body: Interest,user=Depends(current_user)):
        uid=user['id']
        rate_limit(f"interest:{uid}",120,3600)
        with connect() as conn:
            if body.interested:
                if kind=='member' and not member(conn,uid,target_id):
                    raise HTTPException(404,'这位搭子暂未开放资料')
                if kind=='archive':
                    community_contact.visible(conn,target_id)
                    if target_id==0 and author_id(conn)==uid:
                        raise HTTPException(400,'这是你自己的资料')
            conn.execute("""INSERT INTO person_relationships(user_id,target_kind,target_id,interested)
                VALUES(?,?,?,?) ON CONFLICT(user_id,target_kind,target_id) DO UPDATE SET
                interested=excluded.interested,updated_at=CURRENT_TIMESTAMP""",
                (uid,kind,target_id,int(body.interested)))
            if not body.interested:
                aid=author_id(conn)
                alias=('archive',0) if kind=='member' and target_id==aid else ('member',aid) if kind=='archive' and target_id==0 and aid else None
                if alias:
                    conn.execute("UPDATE person_relationships SET interested=0,updated_at=CURRENT_TIMESTAMP WHERE user_id=? AND target_kind=? AND target_id=?",(uid,*alias))
            # Removing a star removes only that mark. History and conversations survive.
        return {'ok':True,'interested':body.interested}
    return router
