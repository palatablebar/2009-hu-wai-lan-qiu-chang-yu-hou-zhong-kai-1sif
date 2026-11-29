from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3

from ..court_rounds.service import canonical, signature
from ..closure_register.records import Missing, Stale, WriteConflict


@dataclass(frozen=True)
class ReopenReceipt:
    sequence: int
    fingerprint: str
    created: str
    operator: str
    previous: str | None
    closures: dict
    plan: dict

    def brief(self):
        return {'sequence': self.sequence, 'fingerprint': self.fingerprint,
                'created': self.created, 'operator': self.operator,
                'previous': self.previous,
                'closures': dict(self.closures)}


class ReopenRegister:
    """二次重签台账。

    重签失败（指纹不符、并发冲突、无开放球场）时不写入任何记录，调用方仍可
    从 head() 回读旧版凭证；撤场球场在 closures 表中持续保留，重签失败也不回收。
    """

    def __init__(self, location):
        self.path = Path(location)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction(write=True) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS reopen_receipts (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT NOT NULL UNIQUE, created TEXT NOT NULL,
                operator TEXT NOT NULL, previous TEXT,
                closures TEXT NOT NULL, plan TEXT NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS reopen_closures (
                venue_group TEXT PRIMARY KEY, reason TEXT NOT NULL,
                since_seq INTEGER NOT NULL, updated TEXT NOT NULL)''')

    @contextmanager
    def transaction(self, write=False):
        connection = sqlite3.connect(self.path, timeout=12, isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _load(self, row):
        if row is None:
            return None
        plan = json.loads(row['plan'])
        if row['fingerprint'] != signature(plan):
            raise WriteConflict('存档内容完整性校验失败')
        return ReopenReceipt(row['seq'], row['fingerprint'], row['created'],
                             row['operator'], row['previous'],
                             json.loads(row['closures']), plan)

    def head(self):
        with self.transaction() as db:
            return self._load(db.execute(
                'SELECT * FROM reopen_receipts ORDER BY seq DESC LIMIT 1').fetchone())

    def active_closures(self):
        with self.transaction() as db:
            rows = db.execute('SELECT * FROM reopen_closures ORDER BY venue_group').fetchall()
            return {row['venue_group']: row['reason'] for row in rows}

    def history(self, after=0, count=20):
        with self.transaction() as db:
            rows = db.execute(
                'SELECT * FROM reopen_receipts WHERE seq>? ORDER BY seq LIMIT ?',
                (after, count)).fetchall()
            return [self._load(row) for row in rows]

    def lookup(self, fingerprint):
        with self.transaction() as db:
            receipt = self._load(db.execute(
                'SELECT * FROM reopen_receipts WHERE fingerprint=?',
                (fingerprint,)).fetchone())
            if receipt is None:
                raise Missing('找不到这次重签凭证')
            return receipt

    def commit(self, plan, requested, expected, operator, closures):
        if not isinstance(operator, str) or not operator.strip() or len(operator.strip()) > 40:
            raise ValueError('签发人须为 1–40 个字符')
        if not isinstance(closures, dict):
            raise ValueError('撤场清单必须是球场到原因的映射')
        with self.transaction(write=True) as db:
            # 单写事务（BEGIN IMMEDIATE 串行化并发签发）内先做幂等回读：
            # 曾经签发过的指纹直接回原凭证——即使撤场回流改变了后续预览字节，
            # 重复提交同一凭证也不算冲突，旧凭证始终保留。
            existing = self._load(db.execute(
                'SELECT * FROM reopen_receipts WHERE fingerprint=?',
                (requested,)).fetchone())
            if existing:
                return existing, False
            actual = signature(plan)
            if actual != requested:
                raise WriteConflict('预览依据已改动，请重新预览')
            if not any(row['units'] for row in plan['rows']):
                raise WriteConflict('没有可开放的球场，保留上一版凭证')
            latest = db.execute(
                'SELECT fingerprint FROM reopen_receipts ORDER BY seq DESC LIMIT 1').fetchone()
            active = latest['fingerprint'] if latest else None
            if expected != active:
                raise Stale('重签清单已被其他交接更新，请重新回读')
            now = datetime.now(timezone.utc).isoformat()
            cursor = db.execute(
                'INSERT INTO reopen_receipts(fingerprint,created,operator,previous,closures,plan)'
                ' VALUES(?,?,?,?,?,?)',
                (actual, now, operator.strip(), active,
                 canonical(closures), canonical(plan)))
            seq = cursor.lastrowid
            for group, reason in sorted(closures.items()):
                db.execute('''INSERT INTO reopen_closures(venue_group,reason,since_seq,updated)
                              VALUES(?,?,?,?)
                              ON CONFLICT(venue_group) DO UPDATE SET reason=excluded.reason,
                              since_seq=reopen_closures.since_seq, updated=excluded.updated''',
                           (group, reason, seq, now))
            return self._load(db.execute(
                'SELECT * FROM reopen_receipts WHERE fingerprint=?',
                (actual,)).fetchone()), True

    def mark_closure(self, group, reason):
        """重签失败路径也可登记撤场：撤下的球场在下次成功重签前不开放。"""
        now = datetime.now(timezone.utc).isoformat()
        with self.transaction(write=True) as db:
            head = db.execute(
                'SELECT seq FROM reopen_receipts ORDER BY seq DESC LIMIT 1').fetchone()
            since = head['seq'] if head else 0
            db.execute('''INSERT INTO reopen_closures(venue_group,reason,since_seq,updated)
                          VALUES(?,?,?,?)
                          ON CONFLICT(venue_group) DO UPDATE SET reason=excluded.reason,
                          since_seq=reopen_closures.since_seq, updated=excluded.updated''',
                       (group, reason, since, now))
