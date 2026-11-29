from dataclasses import dataclass

from ..settings import SPEC
from ..reopening_board.business import evaluate


WET = '现场积水'
WITHDRAWN = '积水撤场'


@dataclass(frozen=True)
class VenueDecision:
    group: str
    zone: str
    open: bool
    tickets: tuple[str, ...]
    reason: str
    predictions: dict
    basis: dict
    wet: bool
    carried_hold: bool


@dataclass(frozen=True)
class BoardRow:
    ticket: str
    group: str
    zone: str
    status: str
    prediction: float
    requested: int
    units: int
    reason: str
    route: str
    basis: str
    source: str
    detail: str
    readings: list
    held: str | None


def _normalized(readings):
    return tuple((value - low) / (high - low)
                 for value, (low, high) in zip(readings, SPEC['ranges']))


def decide_venues(predictions, limit, slack, carry_closures=()):
    """球场（同 group 的区块组合）粒度的开放判定。

    任一区块仍积水，整场撤出开放清单；未补测区块沿用原预测但不单独放行；
    上一班已撤下的球场在重签成功前继续锁定，即使重算读数看似恢复。
    干燥窗判定与首轮业务规则一致：预测加留出误差余量后仍不超阈值才算通过。
    """
    allowance = slack or 0
    carry = dict(carry_closures)
    grouped = {}
    for item in predictions:
        grouped.setdefault(item.group, []).append(item)

    decisions = {}
    for group, members in sorted(grouped.items()):
        members = sorted(members, key=lambda item: item.ticket)
        zones = sorted({item.zone for item in members})
        zone = zones[0]
        wet_members, slow_members = [], []
        for item in members:
            _, _, _, held = evaluate(item, _normalized(item.readings),
                                     item.prediction, limit, allowance)
            if held == WET:
                wet_members.append(item.ticket)
            elif item.prediction + allowance > limit:
                slow_members.append(item.ticket)
        carried = group in carry
        if wet_members:
            reason = f'区块 {", ".join(wet_members)} 仍积水，球场撤出开放清单'
            decisions[group] = VenueDecision(
                group, zone, False, tuple(item.ticket for item in members),
                reason, {item.ticket: item.prediction for item in members},
                {item.ticket: item.basis for item in members}, True, carried)
        elif carried:
            decisions[group] = VenueDecision(
                group, zone, False, tuple(item.ticket for item in members),
                f'上一班已撤场（{carry[group]}），重签完成前保持锁定',
                {item.ticket: item.prediction for item in members},
                {item.ticket: item.basis for item in members}, False, True)
        elif slow_members:
            reason = (f'区块 {", ".join(slow_members)} 干燥耗时超出干燥窗'
                      f'（含留出余量 {allowance:g} 分钟），留待复检')
            decisions[group] = VenueDecision(
                group, zone, False, tuple(item.ticket for item in members),
                reason, {item.ticket: item.prediction for item in members},
                {item.ticket: item.basis for item in members}, False, False)
        else:
            decisions[group] = VenueDecision(
                group, zone, True, tuple(item.ticket for item in members),
                '全场区块均满足干燥窗',
                {item.ticket: item.prediction for item in members},
                {item.ticket: item.basis for item in members}, False, False)
    return decisions


def build_rows(predictions, decisions, limit, slack):
    rows = []
    for item in sorted(predictions, key=lambda item: (-item.prediction, item.ticket)):
        decision = decisions[item.group]
        normalized = _normalized(item.readings)
        score, requested, route, held = evaluate(item, normalized, item.prediction,
                                                 limit, slack or 0)
        if item.novelty and not held:
            held = item.novelty
        if decision.wet:
            held = held or WITHDRAWN
            status, reason, units = '复核', decision.reason, 0
        elif decision.carried_hold:
            held = held or WITHDRAWN
            status, reason, units = '复核', decision.reason, 0
        elif item.basis == '沿用原预测':
            status, reason, units = '等候', item.detail, 0
        elif held:
            status, reason, units = '复核', held, 0
        elif not decision.open:
            status, reason, units = '复核', decision.reason, 0
        else:
            status = '已安排' if requested else '观察'
            reason = route if requested else '当前无需调度'
            units = requested
        rows.append(BoardRow(
            item.ticket, item.group, item.zone, status, item.prediction,
            int(requested), units, reason, route, item.basis, item.source,
            item.detail, list(item.readings), held))
    return rows


def summarize_venues(decisions):
    return [
        {'group': decision.group, 'zone': decision.zone, 'open': decision.open,
         'wet': decision.wet, 'carried_hold': decision.carried_hold,
         'tickets': list(decision.tickets), 'reason': decision.reason,
         'predictions': [{'ticket': ticket, 'prediction': round(value, 6),
                          'basis': decision.basis[ticket]}
                         for ticket, value in sorted(decision.predictions.items())]}
        for decision in sorted(decisions.values(), key=lambda item: item.group)
    ]
