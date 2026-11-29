"""二次重估的训练卫生：截点后实绩不入样，时间留出与首轮一致。"""
import pytest

from court_dry.drying_neighbors.service import fit
from court_dry.reopen_board.workbench import ReopenWorkbench


@pytest.fixture(scope='session')
def reopen():
    return ReopenWorkbench.fixture()


def test_carried_label_ticket_is_not_pending_nor_training(reopen):
    split = reopen.split
    pending_ids = {row.ticket for row in split.pending}
    train_ids = {row.ticket for row in split.train}
    purged_ids = {row.ticket for row in split.purged}
    assert '2009-HLATE' not in pending_ids
    assert '2009-HLATE' not in train_ids
    assert '2009-HLATE' in purged_ids


def test_training_rows_only_hold_labels_confirmed_before_cutoff(reopen):
    cutoff = reopen.snapshot.cutoff
    for row in reopen.split.train:
        assert row.actual is not None
        assert row.verified is not None and row.verified <= cutoff


def test_audit_counts_remain_consistent(reopen):
    audit = reopen.audit
    assert audit['training'] == len(reopen.split.train) >= 24
    assert audit['audit'] == len(reopen.split.audit)
    assert audit['retested_pending'] == len(reopen.split.retested)
    assert audit['unretested_pending'] == len(reopen.split.unretested)
    # 留出集同样不得包含截点后确认的标签。
    for row in reopen.split.audit:
        assert row.verified <= reopen.snapshot.cutoff


def test_model_refit_uses_only_supplied_rows(reopen):
    rebuilt = fit(tuple(reversed(reopen.split.train)))
    probe = reopen.split.pending[0]
    import math
    assert math.isclose(rebuilt.raw(probe), reopen.model.raw(probe), abs_tol=1e-7)


def test_slack_uses_holdout_only(reopen):
    # 留出样本不少于 8 条时给出九十分位绝对误差余量，否则为 None。
    if len(reopen.split.audit) >= 8:
        assert reopen.slack is not None and reopen.slack >= 0
    else:
        assert reopen.slack is None
