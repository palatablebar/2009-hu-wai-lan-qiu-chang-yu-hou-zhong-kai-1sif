from math import ceil, floor
from ..settings import SPEC


def evaluate(row, signals, y, limit, slack):
    a, b, c, d = signals
    latest = y + slack
    if a >= .76 and b > .54:
        return y, 1, '排水再测', '现场积水'
    return max(0, limit - latest), int(latest <= limit), '该区块可重开', None
