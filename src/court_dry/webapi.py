from functools import lru_cache
from pathlib import Path
import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .settings import SPEC
from .workbench import Workbench
from .closure_register.records import Missing, Stale, WriteConflict, export_plan
from .closure_register.service import Register
from .reopen_board.workbench import ReopenWorkbench
from .reopen_register.service import ReopenRegister


class Preview(BaseModel):
    capacity: int | None = None
    limit: float | None = None


class Issue(Preview):
    fingerprint: str
    expected: str | None = None
    operator: str


@lru_cache(maxsize=1)
def work():
    return Workbench.fixture()


@lru_cache(maxsize=1)
def reopen_work():
    return ReopenWorkbench.fixture()


def register():
    location = Path(os.environ.get('APP_STATE', '.state')) / 'receipts.sqlite3'
    return Register(location)


def reopen_register():
    location = Path(os.environ.get('APP_STATE', '.state')) / 'reopen_receipts.sqlite3'
    return ReopenRegister(location)


def prepared(capacity=None, limit=None):
    try:
        return work().preview(capacity, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def prepared_reopen(capacity=None, limit=None):
    try:
        bench = ReopenWorkbench.fixture(reopen_register().active_closures())
        return bench.preview(capacity, limit), bench
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


app = FastAPI(title=SPEC['name'])
assets = Path(__file__).with_name('frontend')
if assets.is_dir():
    app.mount('/static', StaticFiles(directory=assets), name='static')

    @app.get('/', include_in_schema=False)
    def index():
        return FileResponse(assets / 'index.html')

    @app.get('/reopen', include_in_schema=False)
    def reopen_page():
        return FileResponse(assets / 'reopen.html')


@app.get('/healthz')
def health():
    result = work()
    return {'status': 'ready', 'service': SPEC['name'], 'trained': result.audit['training']}


@app.get('/api/profile')
def profile():
    return work().data_profile()


@app.get('/api/model/audit')
def audit():
    return work().audit


@app.get('/api/tickets/{ticket}')
def incident(ticket: str):
    try:
        return work().incident(ticket)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get('/api/plan')
def show_plan(capacity: int | None = None, limit: float | None = None):
    result, fingerprint = prepared(capacity, limit)
    head = register().head()
    return {'plan': result, 'fingerprint': fingerprint, 'active': head.fingerprint if head else None,
            'zones': SPEC['zones'], 'features': SPEC['features']}


@app.get('/api/compare')
def compare_plan(capacity: int | None = None, limit: float | None = None):
    try:
        return work().compare(capacity, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post('/api/plan/issue')
def issue(request: Issue):
    result, _ = prepared(request.capacity, request.limit)
    try:
        receipt, created = register().commit(result, request.fingerprint, request.expected, request.operator)
    except WriteConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {'created': created, 'receipt': receipt.brief()}


@app.get('/api/export')
def export(capacity: int | None = None, limit: float | None = None):
    result, _ = prepared(capacity, limit)
    return Response(export_plan(result), media_type='text/csv',
                    headers={'Content-Disposition': 'attachment; filename=shift-plan.csv'})


@app.get('/api/receipts')
def receipts(after: int = Query(0, ge=0), count: int = Query(20, ge=1, le=100)):
    batch = register().history(after, count)
    return {'items': [row.brief() for row in batch], 'after': batch[-1].sequence if batch else after}


@app.get('/api/receipts/{fingerprint}')
def receipt(fingerprint: str):
    try:
        result = register().lookup(fingerprint)
    except Missing as exc:
        raise HTTPException(404, str(exc)) from exc
    return {'receipt': result.brief(), 'plan': result.plan}


class ReopenIssue(Issue):
    closures: dict[str, str] | None = None


@app.get('/api/reopen/profile')
def reopen_profile():
    return reopen_work().data_profile()


@app.get('/api/reopen/plan')
def reopen_plan(capacity: int | None = None, limit: float | None = None):
    (result, fingerprint), bench = prepared_reopen(capacity, limit)
    head = reopen_register().head()
    return {'plan': result, 'fingerprint': fingerprint,
            'active': head.fingerprint if head else None,
            'active_closures': reopen_register().active_closures(),
            'zones': SPEC['zones'], 'features': SPEC['features']}


@app.post('/api/reopen/issue')
def reopen_issue(request: ReopenIssue):
    (result, _), bench = prepared_reopen(request.capacity, request.limit)
    closures = (request.closures if request.closures is not None
                else bench.closures_from_preview(result))
    try:
        receipt, created = reopen_register().commit(
            result, request.fingerprint, request.expected, request.operator, closures)
    except Stale as exc:
        # 并发冲突：不写台账、不改变撤场状态，调用方回读后再签。
        raise HTTPException(409, str(exc)) from exc
    except WriteConflict as exc:
        # 其他重签失败（指纹不符、无开放球场）不写凭证；本次预览识别出的积水
        # 球场仍登记撤场，已撤下的球场在下次成功重签前保持不开放。
        for venue in result['wet_venues']:
            reason = next(item['reason'] for item in result['venues']
                          if item['group'] == venue)
            reopen_register().mark_closure(venue, reason)
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {'created': created, 'receipt': receipt.brief()}


@app.get('/api/reopen/receipts')
def reopen_receipts(after: int = Query(0, ge=0), count: int = Query(20, ge=1, le=100)):
    batch = reopen_register().history(after, count)
    return {'items': [row.brief() for row in batch],
            'after': batch[-1].sequence if batch else after,
            'closures': reopen_register().active_closures()}


@app.get('/api/reopen/receipts/{fingerprint}')
def reopen_receipt(fingerprint: str):
    try:
        result = reopen_register().lookup(fingerprint)
    except Missing as exc:
        raise HTTPException(404, str(exc)) from exc
    return {'receipt': result.brief(), 'plan': result.plan}
