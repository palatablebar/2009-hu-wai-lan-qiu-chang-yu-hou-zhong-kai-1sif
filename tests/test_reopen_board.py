"""二次重估：补测重估 vs 沿用原预测，球场级积水撤场与干燥窗判定。"""
import pytest

from court_dry.reopen_board.workbench import ReopenWorkbench
from court_dry.reopen_board.venue import decide_venues, build_rows
from court_dry.reopen_board.reassess import reassess


@pytest.fixture(scope='session')
def reopen():
    return ReopenWorkbench.fixture()


def test_retested_tickets_use_new_readings(reopen):
    retested = {item.ticket for item in reopen.split.retested}
    assert {'2009-207', '2009-245', '2009-231'} <= retested
    outcomes = {row.ticket: row for row in reopen.predictions}
    for ticket in retested:
        assert outcomes[ticket].basis == '补测重估'
        assert outcomes[ticket].source == '晚到巡检'


def test_unretested_tickets_keep_original_prediction_with_reason(reopen):
    plan, _ = reopen.preview()
    reused = [row for row in plan['rows'] if row['basis'] == '沿用原预测']
    assert reused
    for row in reused:
        assert row['source'] == '首轮读数'
        assert '未收到补测' in row['detail']
        assert row['units'] == 0
    # 清单上能直接区分两类依据。
    bases = {row['basis'] for row in plan['rows']}
    assert bases == {'补测重估', '沿用原预测'}


def test_puddle_venue_is_fully_withdrawn(reopen):
    plan, _ = reopen.preview()
    assert '组合-20' in plan['wet_venues']
    members = [row for row in plan['rows'] if row['group'] == '组合-20']
    assert len(members) == 2
    assert all(row['units'] == 0 and row['status'] == '复核' for row in members)
    assert all('积水' in row['reason'] for row in members)
    venue = next(v for v in plan['venues'] if v['group'] == '组合-20')
    assert venue['open'] is False and venue['wet'] is True


def test_dry_retested_venue_reopens(reopen):
    plan, _ = reopen.preview()
    for group in ('组合-1', '组合-2'):
        venue = next(v for v in plan['venues'] if v['group'] == group)
        assert venue['open'] is True
        members = [row for row in plan['rows'] if row['group'] == group]
        assert all(row['units'] == 1 for row in members)
        assert all(row['basis'] == '补测重估' for row in members)


def test_slow_drying_venue_waits_under_tighter_limit(reopen):
    plan, _ = reopen.preview(limit=170.0)
    venue = next(v for v in plan['venues'] if v['group'] == '组合-13')
    assert venue['open'] is False and venue['wet'] is False
    assert '干燥窗' in venue['reason']
    assert all(row['units'] == 0 for row in plan['rows']
               if row['group'] == '组合-13')


def test_carried_closure_keeps_venue_locked_even_if_dry():
    # 即使新一轮读数转干，上一班撤下的球场在成功重签前仍不开放。
    bench = ReopenWorkbench.fixture(
        carry_closures={'组合-1': '上一班积水撤场'})
    plan, _ = bench.preview()
    venue = next(v for v in plan['venues'] if v['group'] == '组合-1')
    assert venue['open'] is False and venue['carried_hold'] is True
    members = [row for row in plan['rows'] if row['group'] == '组合-1']
    assert all(row['units'] == 0 and row['status'] == '复核' for row in members)
    assert '组合-1' in plan['carried_closures']


def test_capacity_never_overdraws(reopen):
    for capacity in (0, 2, 6, 9, 40):
        plan, _ = reopen.preview(capacity=capacity)
        assert plan['allocated'] <= capacity
        assert sum(row['units'] for row in plan['rows']) == plan['allocated']
        assert all(0 <= row['units'] <= row['requested']
                   for row in plan['rows'])


def test_invalid_capacity_and_limit_are_rejected(reopen):
    with pytest.raises(ValueError, match='作业额度'):
        reopen.preview(capacity=-1)
    with pytest.raises(ValueError, match='业务阈值'):
        reopen.preview(limit=-1.0)
    with pytest.raises(ValueError, match='业务阈值'):
        reopen.preview(limit=float('inf'))


def test_predictions_are_independent_of_row_order(reopen):
    first = reassess(reopen.snapshot, reopen.split, reopen.model)
    import dataclasses
    reversed_snapshot = dataclasses.replace(
        reopen.snapshot, rows=tuple(reversed(reopen.snapshot.rows)))
    second = reassess(reversed_snapshot, reopen.split, reopen.model)
    assert {row.ticket: row.prediction for row in first} == \
           {row.ticket: row.prediction for row in second}


def test_fingerprint_changes_when_readings_change(reopen):
    _, first = reopen.preview()
    _, second = reopen.preview(limit=170.0)
    assert first != second and len(first) == 64


def test_label_stripped_history_ticket_never_reaches_board(reopen):
    # 2009-HLATE 读数存在但实绩在截点后确认，标签被摘除后不是待处理作业。
    plan, _ = reopen.preview()
    tickets = {row['ticket'] for row in plan['rows']}
    groups = {venue['group'] for venue in plan['venues']}
    assert '2009-HLATE' not in tickets
    assert '原料-H' not in groups
    assert {row['ticket'] for row in plan['rows']} == \
           {row.ticket for row in reopen.split.pending}
