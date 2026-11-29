from dataclasses import dataclass
from datetime import datetime

from ..court_rounds.contracts import Record


@dataclass(frozen=True)
class ReopenRecord:
    """一条在二次签发截点可见的证据，记录其相对首轮截点的可见性。"""

    record: Record
    first_visible: bool
    second_visible: bool
    label_carried: bool

    @property
    def ticket(self):
        return self.record.ticket

    @property
    def group(self):
        return self.record.group

    @property
    def zone(self):
        return self.record.zone

    @property
    def observed(self):
        return self.record.observed

    @property
    def received(self):
        return self.record.received

    @property
    def readings(self):
        return self.record.readings

    @property
    def actual(self):
        return self.record.actual

    @property
    def verified(self):
        return self.record.verified

    @property
    def revision(self):
        return self.record.revision


@dataclass(frozen=True)
class ReopenSnapshot:
    cutoff: datetime
    first_cutoff: datetime
    rows: tuple[ReopenRecord, ...]
    exceptions: tuple[dict, ...]
    late_receipts: tuple[str, ...]
    carried_labels: tuple[str, ...]
