import argparse
import json
from pathlib import Path
import sys

from .closure_register.records import WriteConflict, export_plan
from .closure_register.service import Register
from .workbench import Workbench
from .reopen_board.workbench import ReopenWorkbench, read_reopen_fixture
from .reopen_register.service import ReopenRegister


def main(argv=None):
    parser = argparse.ArgumentParser(description='回放交班证据、复算及签发作业')
    parser.add_argument('--file', type=Path, help='自有交班证据 JSON，默认预置演练')
    parser.add_argument('--state', type=Path, default=Path('.state') / 'receipts.sqlite3')
    parser.add_argument('--reopen-state', type=Path,
                        default=Path('.state') / 'reopen_receipts.sqlite3')
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('preview', 'issue', 'export', 'compare'):
        sub = commands.add_parser(action)
        sub.add_argument('--capacity', type=int)
        sub.add_argument('--limit', type=float)
        if action == 'issue':
            sub.add_argument('--fingerprint', required=True)
            sub.add_argument('--expected')
            sub.add_argument('--operator', required=True)
    for action in ('reopen-preview', 'reopen-issue'):
        sub = commands.add_parser(action)
        sub.add_argument('--capacity', type=int)
        sub.add_argument('--limit', type=float)
        if action == 'reopen-issue':
            sub.add_argument('--fingerprint', required=True)
            sub.add_argument('--expected')
            sub.add_argument('--operator', required=True)
    commands.add_parser('audit')
    commands.add_parser('profile')
    commands.add_parser('reopen-profile')
    history = commands.add_parser('history')
    history.add_argument('--after', type=int, default=0)
    reopen_history = commands.add_parser('reopen-history')
    reopen_history.add_argument('--after', type=int, default=0)
    single = commands.add_parser('receipt')
    single.add_argument('fingerprint')
    reopen_single = commands.add_parser('reopen-receipt')
    reopen_single.add_argument('fingerprint')
    args = parser.parse_args(argv)
    try:
        if args.action == 'history':
            result = [row.brief() for row in Register(args.state).history(args.after)]
        elif args.action == 'receipt':
            row = Register(args.state).lookup(args.fingerprint)
            result = {'receipt': row.brief(), 'plan': row.plan}
        elif args.action == 'reopen-history':
            archive = ReopenRegister(args.reopen_state)
            result = {'items': [row.brief() for row in archive.history(args.after)],
                      'closures': archive.active_closures()}
        elif args.action == 'reopen-receipt':
            row = ReopenRegister(args.reopen_state).lookup(args.fingerprint)
            result = {'receipt': row.brief(), 'plan': row.plan}
        elif args.action.startswith('reopen'):
            payload = (json.loads(args.file.read_text()) if args.file
                       else read_reopen_fixture())
            archive = ReopenRegister(args.reopen_state)
            bench = ReopenWorkbench(payload, archive.active_closures())
            if args.action == 'reopen-profile':
                result = bench.data_profile()
            else:
                plan, fingerprint = bench.preview(args.capacity, args.limit)
                if args.action == 'reopen-issue':
                    row, created = archive.commit(
                        plan, args.fingerprint, args.expected, args.operator,
                        bench.closures_from_preview(plan))
                    result = {'created': created, 'receipt': row.brief()}
                else:
                    result = {'plan': plan, 'fingerprint': fingerprint,
                              'closures': archive.active_closures()}
        else:
            bench = Workbench(json.loads(args.file.read_text())) if args.file else Workbench.fixture()
            if args.action == 'audit':
                result = bench.audit
            elif args.action == 'compare':
                result = bench.compare(args.capacity, args.limit)
            elif args.action == 'profile':
                result = bench.data_profile()
            else:
                plan, fingerprint = bench.preview(args.capacity, args.limit)
                if args.action == 'export':
                    sys.stdout.write(export_plan(plan))
                    return 0
                if args.action == 'issue':
                    row, created = Register(args.state).commit(plan, args.fingerprint, args.expected, args.operator)
                    result = {'created': created, 'receipt': row.brief()}
                else:
                    result = {'plan': plan, 'fingerprint': fingerprint}
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (ValueError, OSError, LookupError, WriteConflict) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
