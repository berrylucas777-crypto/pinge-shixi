from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from test_api import login_verified, make_client
from server.job_sources import PORTALS, Snapshot, collect, parse_page, public_fields
from server.sync_jobs import clean_text, normalize_job, store_snapshot, sync


def job(id=1, title='Software Engineer Intern', **changes):
    return dict({'id': str(id), 'title': title, 'recruit': '实习', 'cities': ['北京'],
                 'countries': ['中国大陆'], 'official_category': '研发', 'description': 'Build useful products.',
                 'requirement': '在校生', 'publish_time': 1792745650028}, **changes)


def put(items, portal='campus', *, complete=True, total=None, note='', pages=1, at=None):
    return store_snapshot(portal, Snapshot({i['id']: i for i in items}, pages, len(items) if total is None else total,
                                          complete, note), at or datetime.now(timezone.utc).isoformat())


def old_job(db):
    with db.connect() as conn:
        conn.execute("""INSERT INTO jobs(id,source,company,title,location,category,url,description,updated_at,checked_at)
            VALUES('figma:1','figma','Figma','Historical intern','Remote','技术 / 工程','https://example.org','text','2026','2026')""")


def test_normalization_is_official_and_differentiates_kinds():
    assert clean_text('<script>bad()</script><p>Hello &amp; welcome</p>') == 'Hello & welcome'
    intern = normalize_job('campus', job(title='Agent评测产品经理'))
    assert intern[0] == 'bytedance:1' and intern[3]=='产品 / 设计' and intern[8:] == ('intern','china')
    assert intern[5]=='https://jobs.bytedance.com/campus/position/1/detail' and '在校生' in intern[6]
    assert normalize_job('campus', job(title='后端开发',recruit='正式'))[8] == 'campus'
    assert normalize_job('experienced', job(title='工程师',recruit='正式'))[8] == 'experienced'
    overseas=normalize_job('global', job(title='Research Scientist Graduate',recruit='正式',countries=['美国'],cities=['西雅图'],publish_time=None))
    assert overseas[8:] == ('campus','americas') and overseas[7]=='' and overseas[5]=='https://joinbytedance.com/search/1'
    with pytest.raises(ValueError):
        normalize_job('campus',job(id='../bad'))


@pytest.mark.parametrize('payload',[None,[],{}, {'code':403},{'code':0,'data':{}},
    {'code':0,'data':{'job_post_list':[{'id':'1','title':''}],'count':1}}])
def test_invalid_responses_are_not_empty_snapshots(payload):
    with pytest.raises(ValueError):
        parse_page(payload)


def test_parser_drops_unnecessary_fields_and_keeps_country():
    row={'id':'1','title':'工程师','city_info':{'name':'圣何塞','parent':{'name':'加州','parent':{'name':'美国','location_type':1}}},
         'department_id':'unnecessary','recommend_id':'unnecessary'}
    items,n=parse_page({'code':0,'data':{'job_post_list':[row],'count':1}})
    pub=public_fields(items[0])
    assert n==1 and pub['countries']==['美国'] and pub['cities']==['圣何塞']
    assert 'department_id' not in pub and 'recommend_id' not in pub


def test_end_of_pagination_and_unstable_snapshots():
    page1=([job(1),job(2)],3,2)
    assert collect('campus',[page1,([job(3)],3,2)]).complete
    assert not collect('campus',[page1],max_pages=1).complete
    assert not collect('campus',[page1,([job(2),job(3)],4,2)]).complete
    assert not collect('campus',[page1,([job(1),job(2)],3,2)]).complete
    interrupted=collect('campus',[page1,([],0,2)])
    assert interrupted.pages==1 and interrupted.total==3 and not interrupted.complete
    assert not collect('campus',[([],0,10)]).complete
    with pytest.raises(ValueError):
        store_snapshot('campus',Snapshot(complete=True),'today')


def test_partial_and_failed_scans_preserve_all_memberships(tmp_path,monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    with client:
        put([job(1),job(2)])
        put([job(1)],'global')
        put([job(3)],complete=False,total=3,note='限页')
        with patch('server.sync_jobs.fetch_portal',return_value=Snapshot(note='网络不可用')):
            assert sync(['campus'])[0]['complete'] is False
        assert client.get('/api/jobs').json()['total']==3
        put([job(3)])
        ids={r['id'] for r in client.get('/api/jobs').json()['jobs']}
        assert ids=={'bytedance:1','bytedance:3'}
        assert client.get('/api/jobs/bytedance:2').json()['active']==0
        assert client.get('/api/jobs/bytedance:1').json()['url']=='https://joinbytedance.com/search/1'


def test_public_filter_pagination_search_and_private_history(tmp_path,monkeypatch):
    client,db=make_client(tmp_path,monkeypatch)
    with client:
        old_job(db)
        put([job(i,title='工程 '+str(i)) for i in range(1,1009)])
        put([job(2000,title='独有词',recruit='正式',countries=['美国'],cities=['西雅图'])],'experienced')
        page=client.get('/api/jobs?offset=1000&limit=7').json()
        assert len(page['jobs'])==7 and page['total']==1009 and page['next_offset']==1007
        last=client.get('/api/jobs?offset=1007&limit=7').json()
        assert len(last['jobs'])==2 and last['next_offset'] is None
        assert not {j['id'] for j in page['jobs']} & {j['id'] for j in last['jobs']}
        assert client.get('/api/jobs?q=独有词&kind=experienced&region=americas').json()['total']==1
        assert client.get('/api/jobs?kind=intern').json()['total']==1008
        assert {s['source'] for s in page['sources']}==set(PORTALS)
        assert client.get('/api/jobs?q=Figma').json()['jobs']==[]
        spotlight=client.get('/api/talk/reading').json()['jobs']
        assert spotlight and all(j['company']=='字节跳动' for j in spotlight)
        assert client.get('/api/jobs/figma:1').status_code==404
        assert client.get('/api/jobs/mine').status_code==401
        assert client.patch('/api/jobs/bytedance:1/action',json={'saved':True}).status_code==401
        login_verified(client,'private@example.com')
        assert client.patch('/api/jobs/figma:1/action',json={'saved':True}).status_code==404
        with db.connect() as c:
            user=c.execute("SELECT id FROM users WHERE email='private@example.com'").fetchone()[0]
            c.execute("INSERT INTO job_actions(user_id,job_id,saved) VALUES(?,'figma:1',1)",(user,))
        assert client.patch('/api/jobs/figma:1/action',json={'stage':'interview'}).json()['stage']=='interview'
        assert client.patch('/api/jobs/bytedance:1/action',json={'saved':True}).json()['saved']==1
        assert client.patch('/api/jobs/bytedance:1/action',json={'stage':'invented'}).status_code==422
        put([job(2)])
        mine={j['id']:j for j in client.get('/api/jobs/mine').json()['jobs']}
        assert mine['bytedance:1']['active']==0 and mine['figma:1']['stage']=='interview'
        client.post('/api/auth/logout');login_verified(client,'other@example.com')
        assert client.get('/api/jobs/mine').json()['jobs']==[]


def test_invalid_snapshot_rolls_back(tmp_path,monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    with client:
        put([job(1)])
        with pytest.raises(ValueError): put([job('../2')])
        assert client.get('/api/jobs').json()['total']==1


def test_unconfirmed_week_old_jobs_do_not_surface_as_open(tmp_path,monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    with client:
        put([job(1)], at='2000-01-01')
        assert client.get('/api/jobs').json()['total']==0
        assert client.get('/api/jobs/bytedance:1').json()['recent']==0
        assert client.get('/api/talk/reading').json()['jobs']==[]
        put([job(1)])
        assert client.get('/api/jobs').json()['total']==1


def test_bundled_index_is_public_only_and_never_overwrites_a_live_scan(tmp_path,monkeypatch):
    from datetime import timedelta
    from server.job_catalog import load_if_fresh,write_index
    import gzip
    client,db=make_client(tmp_path,monkeypatch)
    with client:
        now=datetime.now(timezone.utc)
        seed=tmp_path/'jobs.gz'
        snaps={p:Snapshot({str(i):job(i,title=p,recruit='正式',description='PRIVATE_MARKER',requirement='PRIVATE_MARKER')},1,1,True)
               for i,p in enumerate(PORTALS,1)}
        write_index(seed,snaps,now.isoformat())
        assert b'PRIVATE_MARKER' not in gzip.decompress(seed.read_bytes())
        monkeypatch.setenv('BUNDLED_JOBS','true')
        assert not load_if_fresh(seed,now+timedelta(days=8))
        assert load_if_fresh(seed,now)
        rows=client.get('/api/jobs').json()['jobs']
        assert len(rows)==3 and all(not r['description'] for r in rows)
        put([job(1,title='新的职位名称')])
        assert not load_if_fresh(seed,now)
        assert client.get('/api/jobs/bytedance:1').json()['title']=='新的职位名称'


def test_same_id_uses_preferred_portal_and_retains_other_when_removed(tmp_path,monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    with client:
        put([job(1,title='中文版')])
        put([job(1,title='Second language')],'global')
        item=client.get('/api/jobs/bytedance:1').json()
        assert item['title']=='中文版' and '/campus/' in item['url']
        assert client.get('/api/jobs').json()['total']==1
        put([job(2)])
        assert client.get('/api/jobs/bytedance:1').json()['url']=='https://joinbytedance.com/search/1'


def test_staffing_and_consulting_roles_count_toward_coverage_only(tmp_path,monkeypatch):
    from server.job_catalog import write_index
    import gzip
    client,_=make_client(tmp_path,monkeypatch)
    with client:
        items=[job(1),job(2,title='Third party role',recruit='第三方派遣'),job(3,recruit='劳务/顾问'),job(4,recruit='')]
        put(items,'global')
        page=client.get('/api/jobs').json()
        assert page['total']==1 and page['jobs'][0]['id']=='bytedance:1'
        run=next(x for x in page['sources'] if x['source']=='global')
        assert run['complete'] and run['count']==4 and run['listed_count']==1
        snap=Snapshot({x['id']:x for x in items},1,4,True)
        path=tmp_path/'index.gz'
        write_index(path,dict.fromkeys(PORTALS,snap),datetime.now(timezone.utc).isoformat())
        assert b'Third party role' not in gzip.decompress(path.read_bytes())


def test_verified_change_to_non_direct_is_removed_even_in_partial_scan(tmp_path,monkeypatch):
    client,_=make_client(tmp_path,monkeypatch)
    with client:
        put([job(1),job(2)])
        put([job(1,recruit='劳务/顾问')],complete=False,total=3)
        assert [j['id'] for j in client.get('/api/jobs').json()['jobs']]==['bytedance:2']


def test_moving_scan_rechecks_new_head_without_certifying_removals():
    from server.job_sources import review_head
    snap=Snapshot({'1': job(1)},1,2,False,'翻页期间列表发生变化')
    def head():
        yield [job(2)],2,1
        yield [job(1)],2,1
    with patch('server.job_sources.public_pages',return_value=head()):
        review_head('campus',snap)
    assert set(snap.rows)=={'1','2'} and snap.total==2 and not snap.complete
