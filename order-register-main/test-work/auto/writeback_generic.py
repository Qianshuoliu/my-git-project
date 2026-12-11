# -*- coding: utf-8 -*-
"""通用回写：python writeback_generic.py results_perf.json results_compat.json ..."""
import json
import os
import sys
from collections import Counter

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
XLSX = os.path.join(HERE, "..", "02-testcase", "医院门诊预约挂号系统_测试用例.xlsx")
TODAY = "2026-11-09"


def main(files):
    wb = openpyxl.load_workbook(XLSX)
    ws = wb["测试用例明细"]
    row_of = {}
    for r in range(4, ws.max_row + 1):
        cid = ws.cell(r, 5).value
        if cid:
            row_of[str(cid).strip()] = r

    n = 0
    for f in files:
        p = f if os.path.isabs(f) else os.path.join(HERE, f)
        if not os.path.exists(p):
            print("跳过（不存在）", p); continue
        data = json.load(open(p, encoding="utf-8"))
        for cid, item in data.items():
            r = row_of.get(cid)
            if not r:
                print("未找到", cid); continue
            ws.cell(r, 12).value = item.get("actual", "")
            ws.cell(r, 13).value = item.get("status", "")
            bug = item.get("bug") or item.get("defect") or ""
            ws.cell(r, 14).value = bug
            ws.cell(r, 15).value = "QA自动化"
            ws.cell(r, 16).value = TODAY
            n += 1
    wb.save(XLSX)
    print("写入 %d 条" % n)

    wb2 = openpyxl.load_workbook(XLSX)
    ws2 = wb2["测试用例明细"]
    c = Counter(ws2.cell(r, 13).value for r in range(4, ws2.max_row + 1) if ws2.cell(r, 5).value)
    print(dict(c))


if __name__ == "__main__":
    main(sys.argv[1:] or ["results_perf.json"])
