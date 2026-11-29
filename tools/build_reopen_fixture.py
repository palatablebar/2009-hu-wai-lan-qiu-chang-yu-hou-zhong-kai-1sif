"""确定性合成二次雨后交班证据。

与 sample_data/shift.json 同一演练宇宙：首轮截点 08:00 已交班，第二场雨发生在
上午，二次重签截点为 11:30。脚本只使用标准库与固定常量，不联网、不读取真实记录。
输出 sample_data/reopen_shift.json。

场景覆盖：
- 组合-1、组合-2：补测后转干，可重新开放（补测重估）。
- 组合-5：补测后仍偏湿但无积水，维持等候。
- 组合-20：两张补测均仍积水，整场撤出开放清单。
- 组合-22 等：未补测，沿用原预测并显式标注。
- 历史单 H-LATE：读数首轮可见、实绩在二次截点后确认，标签必须摘除。
- 2009-249 rev3：二次截点后才送达，整单不进入二次视图。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'sample_data' / 'shift.json'
TARGET = ROOT / 'sample_data' / 'reopen_shift.json'

FIRST_CUTOFF = '2026-11-29T08:00:00+08:00'
SECOND_CUTOFF = '2026-11-29T11:30:00+08:00'

RETEST = {
    # 干燥回落，可重新开放
    '2009-207': [34.0, 14.0, 16.0, 150.0],
    '2009-208': [40.0, 16.0, 15.0, 170.0],
    '2009-209': [26.0, 12.0, 18.0, 90.0],
    '2009-210': [33.0, 15.0, 14.0, 130.0],
    # 第二场雨淋湿但未积水（湿度 0.76 以下不触发积水规则），补测后干燥耗时仍超窗
    '2009-215': [75.0, 34.0, 3.5, 310.0],
    '2009-216': [72.0, 30.0, 3.0, 320.0],
    # 更湿的一场：预测加留出余量后超出 175 分钟干燥窗，整场留待复检
    '2009-231': [74.0, 33.0, 2.5, 400.0],
    '2009-232': [73.0, 32.0, 2.0, 430.0],
    # 仍积水：整场必须撤出开放清单
    '2009-245': [88.0, 44.0, 8.0, 95.0],
    '2009-246': [85.0, 41.0, 7.0, 105.0],
}

# 二次截点之后才送达的补测：验证二次截点过滤。
AFTER_SECOND = {
    '2009-249': ([30.0, 14.0, 15.0, 120.0], '2026-11-29T11:45:00+08:00'),
}

# 原 shift.json 中 2009-AFTER 的 verified 已晚于二次截点，天然覆盖标签污染。
DROP_TICKETS = {'2009-AFTER'}


def main():
    payload = json.loads(SOURCE.read_text(encoding='utf-8'))
    output = []
    for row in payload['tickets']:
        ticket = row['ticket']
        if ticket in DROP_TICKETS:
            continue
        item = dict(row)
        if ticket in RETEST:
            item['readings'] = list(RETEST[ticket])
            item['revision'] = max(item['revision'], 2)
            item['observed'] = '2026-11-29T10:30:00+08:00'
            item['received'] = '2026-11-29T11:05:00+08:00'
        output.append(item)

    # 独立的历史单：读数与收单都在首轮截点前，实绩在二次截点后确认。
    output.append({
        'ticket': '2009-HLATE',
        'group': '原料-H',
        'zone': '西区',
        'observed': '2026-11-28T16:00:00+08:00',
        'received': '2026-11-28T16:20:00+08:00',
        'readings': [52.0, 28.0, 12.0, 180.0],
        'actual': 102.6,
        'verified': '2026-11-29T14:00:00+08:00',
        'revision': 1,
    })

    for ticket, (readings, received) in AFTER_SECOND.items():
        source = next(dict(row) for row in output if row['ticket'] == ticket)
        source['readings'] = list(readings)
        source['revision'] = 3
        source['observed'] = '2026-11-29T11:20:00+08:00'
        source['received'] = received

    result = {'cutoff': SECOND_CUTOFF, 'first_cutoff': FIRST_CUTOFF,
              'tickets': output}
    TARGET.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                      encoding='utf-8')
    print(f'wrote {TARGET} with {len(output)} rows')


if __name__ == '__main__':
    main()
