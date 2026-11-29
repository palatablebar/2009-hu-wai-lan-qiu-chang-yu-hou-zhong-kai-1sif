import json
from pathlib import Path

from ..court_rounds.service import signature
from ..reopen_intake.service import reopen_snapshot
from .reassess import (fit_reopen, reassess, reopen_audit, reopen_slack,
                       split_reopen)
from .venue import build_rows, decide_venues, summarize_venues


def read_reopen_fixture():
    location = Path(__file__).resolve().parents[3] / 'sample_data' / 'reopen_shift.json'
    return json.loads(location.read_text(encoding='utf-8'))


class ReopenWorkbench:
    """二次雨后重开工作台：同一批证据、新的签发截点，重估而不污染训练。"""

    def __init__(self, payload, carry_closures=()):
        self.payload = payload
        self.carry_closures = dict(carry_closures)
        self.snapshot = reopen_snapshot(payload['tickets'], payload['cutoff'],
                                        payload['first_cutoff'])
        self.split = split_reopen(self.snapshot)
        self.model = fit_reopen(self.split)
        self.audit = reopen_audit(self.model, self.split)
        self.slack = reopen_slack(self.model, self.split)
        self.source_hash = signature(payload)
        self.predictions = reassess(self.snapshot, self.split, self.model)

    @classmethod
    def fixture(cls, carry_closures=()):
        return cls(read_reopen_fixture(), carry_closures)

    def preview(self, capacity=None, limit=None):
        from ..settings import SPEC
        from math import isfinite
        capacity = SPEC['capacity'] if capacity is None else capacity
        limit = SPEC['limit'] if limit is None else limit
        if type(capacity) is not int or not 0 <= capacity <= 1000:
            raise ValueError('作业额度须为 0–1000 的整数')
        if isinstance(limit, bool) or not isinstance(limit, (float, int)) \
                or not isfinite(limit) or limit < 0:
            raise ValueError('业务阈值须为有限非负数')
        decisions = decide_venues(self.predictions, float(limit), self.slack,
                                  self.carry_closures)
        rows = build_rows(self.predictions, decisions, float(limit), self.slack)
        units = sum(row.units for row in rows)
        if units > capacity:
            # 额度不足时按球场得分整体降级为等候，不拆散同场区块。
            rows = self._shrink_to_capacity(rows, decisions, capacity)
            units = sum(row.units for row in rows)
        wet_groups = sorted(group for group, decision in decisions.items()
                            if decision.wet)
        carried_groups = sorted(group for group, decision in decisions.items()
                                if decision.carried_hold)
        plan = {
            'name': '户外篮球场雨后重开 · 二次重签',
            'algorithm': SPEC['algorithm'], 'target': SPEC['target'], 'unit': SPEC['unit'],
            'cutoff': self.snapshot.cutoff.isoformat(),
            'first_cutoff': self.snapshot.first_cutoff.isoformat(),
            'source_hash': self.source_hash, 'audit': self.audit,
            'capacity': capacity, 'limit': float(limit), 'allocated': units,
            'quarantined': len(self.snapshot.exceptions),
            'late_receipts': list(self.snapshot.late_receipts),
            'labels_excluded': list(self.snapshot.carried_labels),
            'wet_venues': wet_groups, 'carried_closures': carried_groups,
            'venues': summarize_venues(decisions),
            'rows': [row.__dict__ for row in rows],
        }
        return plan, signature(plan)

    @staticmethod
    def _shrink_to_capacity(rows, decisions, capacity):
        open_groups = [decision.group for decision in decisions.values() if decision.open]
        # 以场内最差（最大）预测作为球场紧迫度，越干燥越优先保留。
        rank = {decision.group: max(decision.predictions.values())
                for decision in decisions.values() if decision.open}
        kept, spent = set(), 0
        for group in sorted(open_groups, key=lambda g: (rank[g], g)):
            cost = sum(1 for row in rows if row.group == group and row.units)
            if spent + cost <= capacity:
                kept.add(group)
                spent += cost
        result = []
        for row in rows:
            if row.units and row.group not in kept:
                result.append(row.__class__(**{**row.__dict__, 'units': 0,
                                                'status': '等候',
                                                'reason': '本班额度不足，等待下一班复检'}))
            else:
                result.append(row)
        return result

    def closures_from_preview(self, plan):
        """重签成功后应持久化的撤场球场：积水撤场 + 沿用上一班的撤场。"""
        closures = {}
        for venue in plan['venues']:
            if venue['wet'] or venue['carried_hold']:
                closures[venue['group']] = venue['reason']
        return closures

    def data_profile(self):
        return {
            'cutoff': self.snapshot.cutoff.isoformat(),
            'first_cutoff': self.snapshot.first_cutoff.isoformat(),
            'accepted': len(self.snapshot.rows),
            'excluded': list(self.snapshot.exceptions),
            'late_receipts': list(self.snapshot.late_receipts),
            'labels_excluded_after_cutoff': list(self.snapshot.carried_labels),
            'retested_pending': self.audit.get('retested_pending', 0),
            'unretested_pending': self.audit.get('unretested_pending', 0),
        }
