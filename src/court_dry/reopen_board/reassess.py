from dataclasses import dataclass

from ..drying_neighbors.service import Model, fit, predict
from ..drying_neighbors.explain import training_identity
from ..venue_holdout.service import assess, error_allowance, split_samples


@dataclass(frozen=True)
class ReopenSplit:
    train: tuple
    audit: tuple
    pending: tuple
    purged: tuple
    retested: tuple
    unretested: tuple


def _plain_rows(snapshot_rows):
    return tuple(item.record for item in snapshot_rows)


def split_reopen(snapshot):
    """沿用首轮时间留出规则，但只接受二次截点前确认的实绩。

    截点后才确认实绩的单据标签已在收单层摘除：它们既不能训练，也不属于待处理
    作业，统一归入 purged，避免被误当成未完成的球场区块。
    """
    base = split_samples(_plain_rows(snapshot.rows), snapshot.cutoff)
    carried = set(snapshot.carried_labels)
    pending = tuple(row for row in base.pending if row.ticket not in carried)
    purged = base.purged + tuple(row for row in base.pending if row.ticket in carried)
    pending_ids = {row.ticket for row in pending}
    retested, unretested = [], []
    for item in snapshot.rows:
        if item.ticket not in pending_ids:
            continue
        # 最终留用版本首轮截点不可见，即二次窗口内的补测；否则沿用原预测。
        if not item.first_visible:
            retested.append(item)
        else:
            unretested.append(item)
    return ReopenSplit(base.train, base.audit, pending, purged,
                       tuple(retested), tuple(unretested))


def fit_reopen(split):
    return fit(split.train)


@dataclass(frozen=True)
class ReopenPrediction:
    ticket: str
    group: str
    zone: str
    prediction: float
    distance: float
    novelty: str | None
    basis: str
    source: str
    detail: str
    received: str
    revision: int
    readings: tuple[float, ...]


def reassess(snapshot, split, model: Model):
    """对每张待处理单据给出二次干燥耗时估计并标注依据来源。

    补测单据使用二次截点前可见的新读数重新投影、重新预测；未补测单据沿用
    原预测，并显式记录沿用原因，避免把旧估计伪装成新结论。
    """
    rows = []
    pending_ids = {row.ticket for row in split.pending}
    retested_ids = {item.ticket for item in split.retested}
    for item in snapshot.rows:
        # 只评估真正待处理的球场区块；截点后被摘除标签的历史单不属于本班作业。
        if item.ticket not in pending_ids:
            continue
        result = predict(model, item.record)
        retested = item.ticket in retested_ids
        if retested:
            basis = '补测重估'
            source = '晚到巡检'
            detail = (f'二次截点前收到修订 {item.revision}，新读数重新投影；'
                      f'收单 {item.received.isoformat()}')
        else:
            basis = '沿用原预测'
            source = '首轮读数'
            detail = ('第二场雨后未收到补测，沿用首轮可见读数与预测；'
                      '整场重测前不据此扩大开放')
        rows.append(ReopenPrediction(
            item.ticket, item.group, item.zone, result.value, result.distance,
            result.novelty, basis, source, detail,
            item.received.isoformat(), item.revision, item.readings))
    return tuple(sorted(rows, key=lambda item: item.ticket))


def reopen_audit(model, split):
    audit = assess(model, split)
    audit['training_identity'] = training_identity(split.train)
    audit['retested_pending'] = len(split.retested)
    audit['unretested_pending'] = len(split.unretested)
    return audit


def reopen_slack(model, split):
    return error_allowance(model, split)
