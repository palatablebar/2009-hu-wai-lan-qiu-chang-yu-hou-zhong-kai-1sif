from collections import defaultdict
from datetime import timezone

from ..court_rounds.service import decode, instant
from .contracts import ReopenRecord, ReopenSnapshot


def _strip_future_label(row, cutoff):
    """签发截点之后才确认的实绩不纳入任何样本，读数仍按当时可见版本使用。"""
    if row.verified and row.verified > cutoff:
        from ..court_rounds.contracts import Record
        row = Record(row.ticket, row.group, row.zone, row.observed, row.received,
                     row.readings, None, None, row.revision)
        return row, True
    return row, False


def reopen_snapshot(rows, cutoff, first_cutoff):
    """按二次签发截点重建证据视图。

    - 首轮截点之后才收单的巡检记录标记为晚到，只有在二次截点前送达才可见。
    - 同修订号冲突、无法解码的证据整单隔离，迟到的修订不能抹掉早到版本。
    - 实绩在签发截点之后才确认的，标签一律摘除，不进入训练或留出评估。
    """
    cutoff = instant(cutoff) if isinstance(cutoff, str) else cutoff.astimezone(timezone.utc)
    first_cutoff = (instant(first_cutoff) if isinstance(first_cutoff, str)
                    else first_cutoff.astimezone(timezone.utc))
    if first_cutoff > cutoff:
        raise ValueError('二次签发截点不得早于首轮截点')

    candidates = defaultdict(list)
    diagnostics = []
    late_receipts = set()
    for line, payload in enumerate(rows, start=1):
        try:
            row = decode(payload)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            diagnostics.append({'line': line, 'reason': '无效证据', 'detail': str(exc)})
            continue
        if row.received > cutoff:
            diagnostics.append({'ticket': row.ticket, 'reason': '收单晚于二次截点'})
            continue
        visible_first = row.received <= first_cutoff
        if not visible_first:
            late_receipts.add(row.ticket)
        carried = False
        if row.verified and row.verified > cutoff:
            row, carried = _strip_future_label(row, cutoff)
        candidates[row.ticket].append(ReopenRecord(row, visible_first, True, carried))

    selected, ticket_diagnostics = _resolve_revisions(candidates)
    diagnostics.extend(ticket_diagnostics)
    selected_rows = tuple(sorted(selected, key=lambda item: (item.observed, item.ticket)))
    return ReopenSnapshot(
        cutoff=cutoff, first_cutoff=first_cutoff, rows=selected_rows,
        exceptions=tuple(diagnostics), late_receipts=tuple(sorted(late_receipts)),
        carried_labels=tuple(sorted(item.ticket for item in selected_rows if item.label_carried)))


def _resolve_revisions(candidates):
    """同首轮规则：取最高修订；最高修订冲突则整单隔离。

    晚到修订只在它于二次截点前送达时生效；若它在二次截点后才送达（已在收单层
    排除，不会出现在 candidates 中），则自然留用较早的可见修订。
    """
    selected, diagnostics = [], []
    for ticket, revisions in sorted(candidates.items()):
        latest = max(item.revision for item in revisions)
        latest_rows = {item.record for item in revisions if item.revision == latest}
        if len(latest_rows) != 1:
            diagnostics.append({'ticket': ticket, 'reason': '同修订号证据冲突'})
            continue
        winner = next(item for item in revisions if item.revision == latest)
        selected.append(winner)
    return selected, diagnostics
