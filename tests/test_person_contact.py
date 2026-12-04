from fastapi.testclient import TestClient
from test_api import make_client, login_verified

REQUEST='/api/talk/archive/58/contact-request'
MINE='/api/talk/contact-requests'
ADMIN='/api/admin/person-contact-requests'


def test_exact_person_auth_idempotency_operator_result_and_private_contact(tmp_path,monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('DATA_ADMIN_EMAILS','operator@example.com')
    with client,TestClient(client.app) as admin,TestClient(client.app) as other:
        assert client.post(REQUEST,json={}).status_code==401
        assert client.get(MINE).status_code==401
        uid=login_verified(client,'requester@example.com')['user']['id']
        response=client.post(REQUEST,json={'message':'想交流美客多选品经历'})
        assert response.is_success,response.text
        row=response.json()['request']
        assert row['name']=='七天半' and row['positions'][0]['company']=='美客多' and row['status']=='pending'
        assert row['contact']==''
        assert client.post(REQUEST,json={}).json()['request']['id']==row['id']
        assert client.get(ADMIN).status_code==403
        login_verified(other,'other@example.com')
        assert other.get(MINE).json()['requests']==[]
        assert other.delete(MINE+'/'+str(row['id'])).status_code==409
        login_verified(admin,'operator@example.com')
        assert admin.get(ADMIN).json()['requests'][0]['requester_email']=='requester@example.com'
        path=ADMIN+'/'+str(row['id'])
        result={'status':'provided','channel':'邮箱','contact':'coffee-example@example.com','reply':'本人同意邮件约聊。'}
        assert admin.patch(path,json=result).status_code==400
        assert admin.patch(path,json={**result,'consent_confirmed':True}).is_success
        assert client.get(MINE).json()['requests'][0]['contact']=='coffee-example@example.com'
        assert other.get(MINE).json()['requests']==[]
        assert 'coffee-example@example.com' not in other.get('/api/talk/plaza').text
        assert 'coffee-example@example.com' not in client.get('/api/talk/plaza').text
        assert client.delete(MINE+'/'+str(row['id'])).status_code==409
        with db.connect() as conn:
            assert conn.execute('SELECT user_id,card_id FROM person_contact_requests').fetchall()[0][:]==(uid,58)
            assert conn.execute('SELECT COUNT(*) FROM exchanges').fetchone()[0]==0


def test_cancel_reapply_hidden_person_and_unavailable_response(tmp_path,monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('DATA_ADMIN_EMAILS','operator@example.com')
    with client,TestClient(client.app) as admin:
        login_verified(client)
        login_verified(admin,'operator@example.com')
        r=client.post(REQUEST,json={}).json()['request']
        assert client.delete(MINE+'/'+str(r['id'])).is_success
        assert admin.patch(ADMIN+'/'+str(r['id']),json={'status':'unavailable'}).status_code==409
        repeat=client.post(REQUEST,json={'message':'重新申请'})
        assert repeat.json()['request']['status']=='pending'
        assert repeat.json()['request']['id']==r['id']
        assert admin.patch(ADMIN+'/'+str(r['id']),json={'status':'unavailable','reply':'暂时未联系到本人'}).is_success
        got=client.get(MINE).json()['requests'][0]
        assert got['status']=='unavailable' and not got['contact'] and got['reply']=='暂时未联系到本人'
        with db.connect() as conn:
            conn.execute('INSERT INTO hidden_archive_cards VALUES(58)')
        assert client.post(REQUEST,json={}).status_code==404
        assert client.post(REQUEST.replace('58','98765'),json={}).status_code==404
        assert client.post(REQUEST.replace('58','0'),json={}).json()['request']['name']=='王新越'
