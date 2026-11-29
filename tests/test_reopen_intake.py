"""二次雨后收单：截点可见性、晚到补测与标签污染防护。"""
from copy import deepcopy
from datetime import timedelta
import pytest

from court_dry.reopen_intake.service import reopen_snapshot
from court_dry.reopen_board.workbench import ReopenWorkbench


FIRST = '2026-11-29T08:00:00+08:00'
SECOND = '2026-11-29T11:30:00+08:00'


@pytest.fixture(scope='session')
def reopen():
    return ReopenWorkbench.fixture()


def base_record(**overrides):
    row = {
        'ticket': 'T-1', 'group': '组合-X', 'zone': '东区',
        'observed': '2026-11-29T10:30:00+08:00',
        'received': '2026-11-29T11:00:00+08:00',
        'readings': [30.0, 20.0, 12.0, 150.0],
        'actual': None, 'verified': None, 'revision': 1,
    }
    row.update(overrides)
    return row


def test_late_inspection_is_visible_at_second_cutoff():
    rows = [base_record()]
    snap = reopen_snapshot(rows, SECOND, FIRST)
    assert len(snap.rows) == 1
    assert snap.rows[0].first_visible is False
    assert 'T-1' in snap.late_receipts


def test_record_after_second_cutoff_is_excluded():
    rows = [base_record(received='2026-11-29T11:45:00+08:00')]
    snap = reopen_snapshot(rows, SECOND, FIRST)
    assert snap.rows == ()
    assert snap.exceptions[0]['reason'] == '收单晚于二次截点'


def test_label_confirmed_after_cutoff_never_enters_sample():
    # TRAP-42 的二次版：读数当时可见，但实绩在签发截点后才确认。
    rows = [base_record(actual=102.6, verified='2026-11-29T14:00:00+08:00',
                        observed='2026-11-28T16:00:00+08:00',
                        received='2026-11-28T16:20:00+08:00')]
    snap = reopen_snapshot(rows, SECOND, FIRST)
    selected = snap.rows[0]
    assert selected.actual is None and selected.verified is None
    assert selected.label_carried is True
    assert selected.ticket in snap.carried_labels


def test_late_revision_is_selected_when_earlier_version_exists():
    earlier = base_record(revision=1, received='2026-11-29T07:20:00+08:00',
                          observed='2026-11-29T07:00:00+08:00',
                          readings=[24.0, 19.5, 17.0, 124.8])
    later = base_record(revision=2, received='2026-11-29T11:05:00+08:00',
                        readings=[80.0, 40.0, 8.0, 100.0])
    snap = reopen_snapshot([later, earlier], SECOND, FIRST)
    selected = snap.rows[0]
    # 二次截点前送达的新修订正常生效，但被标记为首轮不可见（补测）。
    assert selected.revision == 2 and selected.first_visible is False
    assert selected.readings == (80.0, 40.0, 8.0, 100.0)


def test_revision_arriving_after_second_cutoff_falls_back():
    earlier = base_record(revision=1, received='2026-11-29T07:20:00+08:00',
                          observed='2026-11-29T07:00:00+08:00')
    later = base_record(revision=2, received='2026-11-29T11:45:00+08:00')
    snap = reopen_snapshot([later, earlier], SECOND, FIRST)
    assert snap.rows[0].revision == 1
    assert any(item['reason'] == '收单晚于二次截点' for item in snap.exceptions)


def test_conflicting_revision_quarantines_ticket():
    a = base_record(revision=2, zone='东区')
    b = base_record(revision=2, zone='西区')
    snap = reopen_snapshot([a, b], SECOND, FIRST)
    assert snap.rows == ()
    assert snap.exceptions[0]['reason'] == '同修订号证据冲突'


def test_invalid_evidence_is_quarantined():
    bad = base_record(readings=['设备断线', 1, 2, 3])
    snap = reopen_snapshot([bad], SECOND, FIRST)
    assert snap.rows == ()
    assert snap.exceptions[0]['reason'] == '无效证据'


def test_cutoff_order_is_validated():
    with pytest.raises(ValueError, match='不得早于'):
        reopen_snapshot([base_record()], FIRST, SECOND)


def test_fixture_excludes_after_cutoff_and_carries_labels(reopen):
    snap = reopen.snapshot
    # 2009-249 rev3 在二次截点后送达，留用 rev1。
    selected = {item.ticket: item for item in snap.rows}
    assert selected['2009-249'].revision == 1
    # 截点后确认实绩的历史单标签被摘除。
    assert selected['2009-HLATE'].actual is None
    assert '2009-HLATE' in snap.carried_labels
    # 无效证据与首轮冲突单仍然隔离。
    reasons = {item.get('reason') for item in snap.exceptions}
    assert {'无效证据', '同修订号证据冲突'} <= reasons
