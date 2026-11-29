"""二次重签台账：幂等回读、失败保留旧凭证、撤场状态持久化。"""
from concurrent.futures import ThreadPoolExecutor
import pytest

from court_dry.court_rounds.service import signature
from court_dry.closure_register.records import Missing, Stale, WriteConflict
from court_dry.reopen_board.workbench import ReopenWorkbench
from court_dry.reopen_register.service import ReopenRegister


@pytest.fixture(scope='session')
def reopen():
    return ReopenWorkbench.fixture()


@pytest.fixture
def archive(tmp_path):
    return ReopenRegister(tmp_path / 'reopen.sqlite3')


def signed(bench, **params):
    plan, fingerprint = bench.preview(**params)
    return plan, fingerprint, bench.closures_from_preview(plan)


def test_successful_issue_persists_receipt_and_closures(archive, reopen):
    plan, key, closures = signed(reopen)
    receipt, created = archive.commit(plan, key, None, '交班乙', closures)
    assert created and receipt.sequence == 1
    assert receipt.closures == closures and '组合-20' in receipt.closures
    assert archive.active_closures() == closures
    assert archive.head().fingerprint == key


def test_duplicate_issue_returns_original_receipt(archive, reopen):
    plan, key, closures = signed(reopen)
    first, saved = archive.commit(plan, key, None, '交班乙', closures)
    # 撤场回流改变了后续预览的字节，但同一指纹仍回原凭证。
    again, duplicate = archive.commit(plan, key, key, '交班丙', closures)
    assert saved and not duplicate
    assert again == first and again.operator == '交班乙'


def test_stale_conflict_keeps_previous_receipt(archive, reopen):
    plan, key, closures = signed(reopen)
    archive.commit(plan, key, None, '第一班', closures)
    plan_b, key_b, closures_b = signed(reopen, limit=170.0)
    with pytest.raises(Stale):
        archive.commit(plan_b, key_b, '过期指纹', '第二班', closures_b)
    assert archive.head().fingerprint == key
    # 撤场状态在失败后仍然保留。
    assert '组合-20' in archive.active_closures()


def test_fingerprint_mismatch_is_rejected(archive, reopen):
    plan, _, closures = signed(reopen)
    with pytest.raises(WriteConflict, match='已改动'):
        archive.commit(plan, 'invalid', None, '交接员', closures)
    assert archive.history() == []


def test_empty_open_list_cannot_be_issued(archive, reopen):
    plan, key, closures = signed(reopen, capacity=0)
    assert not any(row['units'] for row in plan['rows'])
    with pytest.raises(WriteConflict, match='保留上一版凭证'):
        archive.commit(plan, key, None, '交接员', closures)
    assert archive.history() == []


def test_concurrent_same_preview_is_single_write(archive, reopen):
    plan, key, closures = signed(reopen)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(
            lambda n: archive.commit(plan, key, None, str(n), closures), range(3)))
    assert sum(created for _, created in results) == 1
    assert len(archive.history()) == 1


def test_closures_survive_reopen_and_block_next_board(archive, reopen):
    plan, key, closures = signed(reopen)
    archive.commit(plan, key, None, '交班乙', closures)
    persisted = archive.active_closures()
    next_bench = ReopenWorkbench.fixture(persisted)
    next_plan, _ = next_bench.preview()
    assert '组合-20' in next_plan['carried_closures']
    assert all(row['units'] == 0 for row in next_plan['rows']
               if row['group'] == '组合-20')


def test_mark_closure_works_without_any_receipt(archive):
    archive.mark_closure('组合-99', '巡检发现积水')
    assert archive.active_closures() == {'组合-99': '巡检发现积水'}


def test_reopened_archive_keeps_history(archive, reopen):
    plan, key, closures = signed(reopen)
    archive.commit(plan, key, None, '交接员', closures)
    assert ReopenRegister(archive.path).lookup(key).plan == plan
    with pytest.raises(Missing):
        archive.lookup('missing')


def test_two_distinct_previews_form_a_chain(archive, reopen):
    plan_a, key_a, closures_a = signed(reopen)
    first, _ = archive.commit(plan_a, key_a, None, '甲', closures_a)
    plan_b, key_b, closures_b = signed(reopen, limit=170.0)
    second, created = archive.commit(plan_b, key_b, key_a, '乙', closures_b)
    assert created and second.previous == first.fingerprint
    assert [row.sequence for row in archive.history()] == [1, 2]
