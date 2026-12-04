import importlib
from fastapi.testclient import TestClient
from test_api import make_client, login_verified

PEOPLE='/api/talk/people'


def star(client,kind,id,selected=True):
    return client.put(f'{PEOPLE}/{kind}/{id}/interest',json={'interested':selected})


def slate(db,uid,ids,period):
    main=importlib.import_module('server.main')
    with db.connect() as conn:
        main._write_matches(conn,uid,period,[{'candidate_id':id,'score':80,'reason':'相关项目',
            'can_share':'SQL 分析','wants':'数据分析','shared_tags':['SQL']} for id in ids])


def test_interest_is_private_persistent_and_does_not_invite(tmp_path,monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    with client,TestClient(client.app) as host,TestClient(client.app) as other:
        assert client.get(PEOPLE).status_code==401
        assert star(client,'archive',58).status_code==401
        uid=login_verified(client,'reader@example.com')['user']['id']
        hid=login_verified(host,'host@example.com')['user']['id']
        host.put('/api/talk/topic',json={'topic':'做过 SQL 留存看板','publish':True})
        assert star(client,'member',hid).is_success
        assert star(client,'member',hid).is_success
        assert star(client,'archive',58).is_success
        rows=client.get(PEOPLE).json()['people']
        assert len(rows)==2 and all(r['interested'] and r['sources']==['interest'] for r in rows)
        assert next(r for r in rows if r['kind']=='member')['can_message']
        assert next(r for r in rows if r['kind']=='archive')['positions'][0]['company']=='美客多'
        login_verified(other,'other@example.com')
        assert other.get(PEOPLE).json()['people']==[]
        assert star(other,'member',uid).status_code==404
        assert star(client,'member',uid).status_code==404
        with db.connect() as conn:
            assert not conn.execute('SELECT COUNT(*) FROM exchanges').fetchone()[0]
            assert not conn.execute('SELECT COUNT(*) FROM person_contact_requests').fetchone()[0]
            assert conn.execute('SELECT COUNT(*) FROM person_relationships WHERE user_id=?',(uid,)).fetchone()[0]==2
        assert star(client,'archive',58,False).is_success
        assert len(client.get(PEOPLE).json()['people'])==1
        host.put('/api/talk/topic',json={'topic':'','publish':False})
        row=client.get(PEOPLE).json()['people'][0]
        assert not row['available'] and row['experience']=='' and row['name']=='这位搭子已收起资料'
        assert star(client,'member',hid,False).is_success
        assert not client.get(PEOPLE).json()['people']


def test_recommendations_survive_new_round_and_merge_interest_and_chat(tmp_path,monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    with client,TestClient(client.app) as host,TestClient(client.app) as second:
        uid=login_verified(client,'reader@example.com')['user']['id']
        hid=login_verified(host,'host@example.com')['user']['id']
        sid=login_verified(second,'second@example.com')['user']['id']
        host.post('/api/me/onboard',json={'experience':'我用 SQL 做过留存分析','looking_for':'','content_confirmed':True,'ask_scope':'matches'})
        with db.connect() as conn:
            conn.execute("UPDATE users SET pool_status='active' WHERE id=?",(hid,))
        client.post('/api/me/onboard',json={'looking_for':'想学 SQL 分析','content_confirmed':True})
        slate(db,uid,[hid],'round-1')
        assert star(client,'member',hid).is_success
        slate(db,uid,[sid],'round-2')
        rows=client.get(PEOPLE).json()['people']
        assert len(rows)==2 and next(p for p in rows if p['target_id']==hid)['sources']==['interest','recommendation']
        # Historical recommended members remain contactable after replacement of the current slate.
        res=client.post('/api/talk/invites',json={'recipient_id':hid,'question':'我想聊聊你的 SQL 项目'})
        assert res.is_success,res.text
        rows=client.get(PEOPLE).json()['people']
        assert len(rows)==2
        row=next(r for r in rows if r['target_id']==hid)
        assert row['exchange_id']==res.json()['id'] and row['sources']==['interest','recommendation','chat']
        assert star(client,'member',hid,False).is_success
        row=next(r for r in client.get(PEOPLE).json()['people'] if r['target_id']==hid)
        assert not row['interested'] and set(row['sources'])=={'recommendation','chat'}
        host.patch('/api/me',json={'ask_scope':'off'})
        assert not next(r for r in client.get(PEOPLE).json()['people'] if r['target_id']==hid)['available']


def test_archive_interest_and_manual_request_are_one_person(tmp_path,monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    with client:
        login_verified(client)
        star(client,'archive',58)
        request=client.post('/api/talk/archive/58/contact-request',json={}).json()['request']
        rows=client.get(PEOPLE).json()['people']
        assert len(rows)==1 and set(rows[0]['sources'])=={'interest','contact'}
        assert rows[0]['request_id']==request['id'] and rows[0]['interested']
        star(client,'archive',58,False)
        assert len(client.get(PEOPLE).json()['people'])==1


def test_author_signed_card_merges_with_actual_account_and_unstars_both_aliases(tmp_path,monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('PLAZA_AUTHOR_EMAIL','author@example.com')
    with client,TestClient(client.app) as author:
        login_verified(client)
        star(client,'archive',0)
        aid=login_verified(author,'author@example.com')['user']['id']
        author.put('/api/talk/topic',json={'topic':'可以交流社交产品经验','publish':True})
        star(client,'member',aid)
        rows=client.get(PEOPLE).json()['people']
        assert len(rows)==1 and rows[0]['key']=='member:'+str(aid) and rows[0]['archive_id']==0
        assert rows[0]['name']=='王新越'
        star(client,'member',aid,False)
        assert not client.get(PEOPLE).json()['people']
