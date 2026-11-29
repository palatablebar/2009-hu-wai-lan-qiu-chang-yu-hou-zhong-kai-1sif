"""二次重开 HTTP 接口契约。"""
import pytest
from fastapi.testclient import TestClient

from court_dry.webapi import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('APP_STATE', str(tmp_path))
    return TestClient(app)


def test_reopen_profile_explains_visibility(client):
    body = client.get('/api/reopen/profile').json()
    assert body['cutoff'] > body['first_cutoff']
    assert '2009-245' in body['late_receipts']
    assert body['labels_excluded_after_cutoff'] == ['2009-HLATE']
    assert any(item['reason'] == '无效证据' for item in body['excluded'])


def test_reopen_plan_shows_basis_and_wet_venue(client):
    body = client.get('/api/reopen/plan').json()
    plan = body['plan']
    assert plan['wet_venues'] == ['组合-20']
    assert plan['allocated'] > 0
    bases = {row['basis'] for row in plan['rows']}
    assert bases == {'补测重估', '沿用原预测'}
    reused = next(row for row in plan['rows'] if row['basis'] == '沿用原预测')
    assert '未收到补测' in reused['detail']
    assert body['active'] is None


def test_reopen_issue_and_idempotent_reread(client):
    preview = client.get('/api/reopen/plan').json()
    response = client.post('/api/reopen/issue', json={
        'fingerprint': preview['fingerprint'],
        'expected': preview['active'], 'operator': '领班甲'})
    assert response.status_code == 200
    receipt = response.json()['receipt']
    assert '组合-20' in receipt['closures']
    again = client.post('/api/reopen/issue', json={
        'fingerprint': preview['fingerprint'],
        'expected': preview['fingerprint'], 'operator': '领班乙'})
    assert again.status_code == 200 and again.json()['created'] is False
    assert again.json()['receipt']['operator'] == '领班甲'


def test_failed_issue_keeps_old_receipt_and_closure(client):
    preview = client.get('/api/reopen/plan').json()
    client.post('/api/reopen/issue', json={
        'fingerprint': preview['fingerprint'], 'operator': '领班甲'})
    zero = client.get('/api/reopen/plan?capacity=0').json()
    failure = client.post('/api/reopen/issue', json={
        'capacity': 0, 'fingerprint': zero['fingerprint'],
        'expected': preview['fingerprint'], 'operator': '领班乙'})
    assert failure.status_code == 409
    items = client.get('/api/reopen/receipts').json()
    assert len(items['items']) == 1
    assert '组合-20' in items['closures']
    # 撤下的球场在新预览中仍不开放。
    rows = client.get('/api/reopen/plan').json()['plan']['rows']
    assert all(row['units'] == 0 for row in rows if row['group'] == '组合-20')


def test_stale_expected_fingerprint_conflicts(client):
    preview = client.get('/api/reopen/plan').json()
    client.post('/api/reopen/issue', json={
        'fingerprint': preview['fingerprint'], 'operator': '领班甲'})
    other = client.get('/api/reopen/plan?limit=170').json()
    response = client.post('/api/reopen/issue', json={
        'limit': 170, 'fingerprint': other['fingerprint'],
        'expected': 'stale', 'operator': '领班乙'})
    assert response.status_code == 409


def test_receipts_endpoints_and_missing_404(client):
    preview = client.get('/api/reopen/plan').json()
    client.post('/api/reopen/issue', json={
        'fingerprint': preview['fingerprint'], 'operator': '领班甲'})
    page = client.get('/api/reopen/receipts').json()
    assert page['items'][0]['fingerprint'] == preview['fingerprint']
    detail = client.get('/api/reopen/receipts/' + preview['fingerprint'])
    assert detail.status_code == 200
    assert detail.json()['plan']['cutoff'] == preview['plan']['cutoff']
    assert client.get('/api/reopen/receipts/nope').status_code == 404


def test_invalid_capacity_returns_422(client):
    assert client.get('/api/reopen/plan?capacity=-3').status_code == 422
