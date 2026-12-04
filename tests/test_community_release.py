import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from test_api import make_client, login_verified
from test_jobs import job, put
from server import resumes
from server.resume_worker import read

HEADERS = {'X-Pingo-Client':'1', 'Content-Type':'application/octet-stream'}
TEXT = '项目经历\n我搭建了 Python 数据看板，用 SQL 分析业务留存。\n邮箱：private@example.com\n联系电话：13912345678\n求职意向：算法工程师'


def upload(client, content, fmt='txt', mode='basic'):
    return client.post('/api/resume/preview', params={'fmt':fmt, 'mode':mode}, headers=HEADERS, content=content)


def test_resume_privacy_permission_fallback_and_no_write(tmp_path, monkeypatch):
    client, db = make_client(tmp_path,monkeypatch)
    calls = []
    async def ai(content):
        assert 'private@example.com' not in content and '13912345678' not in content and '算法工程师' not in content
        calls.append(content)
        return {'tags':['Python','SQL'], 'summary':'我做过一套数据看板。'}
    monkeypatch.setattr(resumes,'ark_extract',ai)
    monkeypatch.delenv('ARK_API_KEY',raising=False)
    with client:
        assert client.get('/api/resume/options').json()['ai_available'] is False
        raw = TEXT.encode()
        basic = upload(client,raw).json()
        assert {'Python','SQL'} <= set(basic['tags']) and '算法' not in basic['tags']
        assert basic['processor']=='basic' and '看板' in basic['summary']
        assert upload(client,raw,mode='ai').status_code == 503
        monkeypatch.setenv('ARK_API_KEY','test-only')
        assert upload(client,raw).json()['processor']=='basic' and not calls
        result = upload(client,raw,mode='ai').json()
        assert len(calls)==1 and result['processor']=='ai' and result['fields']==[{'name':'技能工具','tags':['Python','SQL']}]
        async def failed(content):
            raise ValueError('simulated provider failure')
        monkeypatch.setattr(resumes,'ark_extract',failed)
        result = upload(client,raw,mode='ai').json()
        assert result['notice'] and result['processor']=='basic' and 'text' not in result
        assert upload(client,b'','txt').status_code==422
        assert upload(client,b'text','exe').status_code==415
        assert upload(client,b'bad','pptx').status_code==422
        assert upload(client,b'blank','jpg').status_code==415
        assert upload(client,b'x'*(6*1024**2+1)).status_code==413
        assert client.get('/api/me').status_code == 401
        with db.connect() as conn:
            assert not conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        assert 'private@example.com' not in json.dumps(result)


@pytest.mark.parametrize('fmt', ['docx','pptx'])
def test_office_uses_visible_body_not_metadata(fmt):
    f=io.BytesIO()
    ns={'docx':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','pptx':'http://schemas.openxmlformats.org/drawingml/2006/main'}[fmt]
    with ZipFile(f,'w') as z:
        xml='<root xmlns:a="'+ns+'"><a:p><a:t>我负责 Python 和 SQL 项目的用户留存分析</a:t></a:p></root>'
        if fmt=='pptx':
            z.writestr('ppt/presentation.xml','<root/>')
        z.writestr('word/document.xml' if fmt=='docx' else 'ppt/slides/slide1.xml',xml)
        z.writestr('docProps/core.xml','secret-author')
    out=read(f.getvalue(),fmt)
    assert {'SQL','Python'} <= set(out['tags']) and 'secret-author' not in str(out)


def test_scanned_pdf_and_text_pdf():
    from pypdf import PdfWriter
    from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
    w=PdfWriter()
    page=w.add_blank_page(500,500)
    blank=io.BytesIO();w.write(blank)
    with pytest.raises(ValueError,match='扫描版'):
        read(blank.getvalue(),'pdf')
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
    stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 20 300 Td (I built a Python project using SQL.) Tj ET')
    page[NameObject('/Contents')]=w._add_object(stream)
    pdf=io.BytesIO();w.write(pdf)
    result=read(pdf.getvalue(),'pdf')
    assert {'Python','SQL'} <= set(result['tags']) and 'Python project' in result['summary']


def test_image_goes_to_vision_only_by_choice(tmp_path,monkeypatch):
    from PIL import Image
    client,_=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('ARK_API_KEY','test-only')
    image=io.BytesIO();Image.new('RGB',(120,60),'white').save(image,format='PNG')
    async def ai(content):
        assert content[0]['image_url']['url'].startswith('data:image/jpeg;base64,')
        return {'tags':['研发'],'summary':'我开发了一套工具。'}
    monkeypatch.setattr(resumes,'ark_extract',ai)
    with client:
        assert upload(client,image.getvalue(),'png').status_code==415
        assert upload(client,image.getvalue(),'png','ai').json()['processor']=='ai'
        assert upload(client,b'not a JPEG','jpg','ai').status_code==422


def test_archived_cards_never_create_members_and_signed_projects_require_actual_opt_in(tmp_path, monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('PLAZA_AUTHOR_EMAIL','author@example.com')
    with client, TestClient(client.app) as guest:
        path='/api/talk/plaza'
        home=guest.get(path).json()
        assert not home['people'] and len(home['archive'])==53
        assert all(set(card)=={'id','offer','seek','name','positions','named_company','highlights','city'} for card in home['archive'])
        assert len({c['id'] for c in home['archive']})==53
        assert not any(c['offer'] for c in home['archive'] if c['id']==15)
        assert len(home['featured']['projects'])==3 and home['featured']['recipient_id'] is None
        assert all(t['count']>=3 for t in home['discussion_topics'])
        assert not guest.get(path,params={'q':'无此项目关键字'}).json()['archive']
        assert len(guest.get(path,params={'q':'妆辩'}).json()['featured']['projects'])==1
        assert 'archive' not in guest.get(path,params={'before':80}).json()
        with db.connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]==0
        uid=login_verified(client,'author@example.com')['user']['id']
        assert guest.get(path).json()['featured']['recipient_id'] is None
        client.put('/api/talk/topic',json={'publish':True,'topic':'欢迎交流我的项目经历'})
        assert guest.get(path).json()['featured']['recipient_id']==uid
        assert client.get(path).json()['featured']['recipient_id'] is None
        client.put('/api/talk/topic',json={'publish':False,'topic':''})
        assert guest.get(path).json()['featured']['recipient_id'] is None


def test_interview_scope_approval_withdraw_and_legacy_work(tmp_path, monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('DATA_ADMIN_EMAILS','moderator@example.com')
    with client, TestClient(client.app) as guest:
        put([job(1),job(2)])
        url='/api/jobs/bytedance:1/experiences'
        assert guest.get(url+'?kind=interview').json()=={'experiences':[], 'scope':'job'}
        body={'kind':'interview','year':2025,'body':'二面我被问到如何验证项目假设，提前准备实际试过的方法很有帮助。','confirmed':True}
        assert guest.post(url,json=body).status_code==401
        login_verified(client,'writer@example.com')
        res=client.post(url,json=body).json()['experience']
        assert res['status']=='pending' and not guest.get(url+'?kind=interview').json()['experiences']
        assert client.get(url+'/mine?kind=interview').json()['experiences'] and not client.get(url+'/mine').json()['experiences']
        with TestClient(client.app) as admin:
            login_verified(admin,'moderator@example.com')
            assert admin.get('/api/admin/job-experiences').json()['experiences'][0]['kind']=='interview'
            assert admin.patch('/api/admin/job-experiences/'+str(res['id']),json={'status':'published'}).is_success
        assert len(guest.get(url+'?kind=interview').json()['experiences'])==1 and not guest.get(url).json()['experiences']
        assert not guest.get(url.replace('bytedance:1','bytedance:2')+'?kind=interview').json()['experiences']
        assert not guest.get('/api/talk/reading').json()['notes']
        assert client.delete('/api/job-experiences/'+str(res['id'])).is_success
        assert not guest.get(url+'?kind=interview').json()['experiences']


def test_scanned_pdf_requires_ai_choice_and_limits_shared_pages(tmp_path,monkeypatch):
    from PIL import Image, ImageDraw
    client,_=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('ARK_API_KEY','test-only')
    pages=[]
    for i in range(4):
        page=Image.new('RGB',(420,240),'white')
        ImageDraw.Draw(page).text((25,40),f'Sample project {i}, implemented a Python API.',fill='black',font_size=16)
        pages.append(page)
    f=io.BytesIO()
    pages[0].save(f,'PDF',save_all=True,append_images=pages[1:])
    calls=[]
    async def ai(content):
        calls.append([v['type'] for v in content])
        return {'tags':['Python'],'summary':'我写过 Python 接口。'}
    monkeypatch.setattr(resumes,'ark_extract',ai)
    with client:
        assert upload(client,f.getvalue(),'pdf').status_code==422 and not calls
        reply=upload(client,f.getvalue(),'pdf','ai')
        assert reply.is_success, reply.text
        assert calls==[['image_url','image_url','image_url','text']]
        assert '前三页' in reply.json()['notice'] and reply.json()['processor']=='ai'


def test_archive_correction_and_withdrawal_without_exposing_requester(tmp_path,monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    monkeypatch.setenv('DATA_ADMIN_EMAILS','editor@example.com')
    path='/api/talk/archive/1/flag'
    data={'reason':'希望撤下这张卡','note':'本人希望停止公开'}
    with client, TestClient(client.app) as admin:
        assert client.post(path,json=data).status_code==401
        login_verified(client,'reader@example.com')
        assert client.post(path,json=data).is_success
        assert client.get('/api/admin/archive-cards').status_code==403
        login_verified(admin,'editor@example.com')
        row=admin.get('/api/admin/archive-cards').json()['cards'][0]
        assert row['flags']==[data] and row['hidden'] is False
        assert 'reader@example.com' not in str(row)
        assert admin.patch('/api/admin/archive-cards/1',json={'hidden':True}).is_success
        assert all(c['id']!=1 for c in client.get('/api/talk/plaza').json()['archive'])
        assert admin.get('/api/admin/archive-cards').json()['cards'][0]['hidden']
        assert admin.patch('/api/admin/archive-cards/1',json={'hidden':False}).is_success
        assert len(client.get('/api/talk/plaza').json()['archive'])==53


def test_person_cards_prioritize_sourced_employers_and_find_by_company(tmp_path, monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    with client:
        home=client.get('/api/talk/plaza').json()
        author=home['featured']
        assert [(p['company'],p['department']) for p in author['positions']]==[
            ('抖音','社交与互动线'),('Soul','群聊业务组 · AI 业务探索线')]
        assert [c['id'] for c in home['archive'][:3]]==[22,55,58]
        seek=next(c for c in home['archive'] if c['id']==15)
        assert not seek['positions'] and not seek['offer']
        hit=client.get('/api/talk/plaza',params={'q':'百度'}).json()['archive']
        assert [c['id'] for c in hit]==[22]
        assert hit[0]['name']=='阴月有晴'
        assert [(p['company'],p['role']) for p in hit[0]['positions']]==[
            ('百度','产品运营'),('完美世界','用户运营'),('掌趣','游戏运营')]
        assert client.get('/api/talk/plaza',params={'q':'抖音'}).json()['featured']['name']=='王新越'
    from server.plaza import identity
    assert identity('想去百度做产品经理')==[]
    assert identity('没有在抖音做过项目')==[]
    assert identity('我在百度做过产品运营')[0]['company']=='百度'
