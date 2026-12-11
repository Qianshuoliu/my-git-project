# -*- coding: utf-8 -*-
"""回写 TC-091 ~ TC-119 结果到用例表"""
import json
import os

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
XLSX = os.path.join(HERE, "..", "02-testcase", "医院门诊预约挂号系统_测试用例.xlsx")
RES = os.path.join(HERE, "results_sched.json")

CUSTOM = {
    "TC-091": "日期传空串返回「放号日期格式不正确，应为 yyyy-MM-dd」；不传 date 参数返回 HTTP 400，均未写入数据",
    "TC-101": "同一医生同一日期时段重复放号返回「放号成功」，记录数 3→6，排号出现 1,1,2,2,3,3 重复，未去重也未覆盖",
    "TC-115": "患者账号（ROLE_USER）调用 /zwz/doctorScheduling/addNumber 返回「放号成功」，号源记录 0→2，越权放号成功",
}
BUG = {"TC-101": "BUG-023", "TC-115": "BUG-024"}


def main():
    data = json.load(open(RES, encoding="utf-8"))
    wb = openpyxl.load_workbook(XLSX)
    ws = wb["测试用例明细"]
    row_of = {}
    for r in range(4, ws.max_row + 1):
        cid = ws.cell(r, 5).value
        if cid:
            row_of[str(cid).strip()] = r

    n = 0
    for cid, item in data.items():
        r = row_of.get(cid)
        if not r:
            print("未找到", cid)
            continue
        ws.cell(r, 12).value = CUSTOM.get(cid, item["actual"])
        ws.cell(r, 13).value = item["status"]
        ws.cell(r, 14).value = BUG.get(cid, "")
        ws.cell(r, 15).value = "QA自动化"
        ws.cell(r, 16).value = "2026-11-09"
        n += 1
    wb.save(XLSX)
    print("写入 %d 条" % n)

    wb2 = openpyxl.load_workbook(XLSX)
    ws2 = wb2["测试用例明细"]
    from collections import Counter
    c = Counter(ws2.cell(r, 13).value for r in range(4, ws2.max_row + 1) if ws2.cell(r, 5).value)
    print(dict(c))


if __name__ == "__main__":
    main()
