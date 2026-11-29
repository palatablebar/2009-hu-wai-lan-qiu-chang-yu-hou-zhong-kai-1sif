from dataclasses import replace
from court_dry.settings import SPEC
from court_dry.reopening_board.allocation import choose
from court_dry.reopening_board.business import evaluate
from court_dry.reopening_board.service import Candidate


def candidate(ticket, group, score, units=1, route='普通', held=None, raw=(0,0,0,0), zone=None):
    return Candidate(ticket, group, zone or SPEC['zones'][0], .5, raw, score, units, route, held, None)


def test_field_rule_with_known_readings(bench):
    record = bench.split.pending[0]
    assert evaluate(record,(.9,.7,.4,.5),50,175,10)[3] == '现场积水'


def test_domain_allocation_with_exact_expected_tasks():
    rows = [candidate('a','g',4),candidate('b','g',3,held='积水'),candidate('c','h',2),candidate('d','h',1)]
    assert choose(rows, 4) == {'c':1,'d':1}
    assert choose(list(reversed(rows)), 4) == {'c':1,'d':1}
