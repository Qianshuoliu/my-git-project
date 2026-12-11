# -*- coding: utf-8 -*-
"""回写 TC-120 ~ TC-154 结果到用例表"""
import json
import os

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
XLSX = os.path.join(HERE, "..", "02-testcase", "医院门诊预约挂号系统_测试用例.xlsx")
RES = os.path.join(HERE, "results_booking.json")

CUSTOM = {
    "TC-124": "noeDate=是 请求 HTTP 200 但响应体为空；后端日志 SQLSyntaxErrorException: Table 'order.t_doctor' doesn't exist"
              "（代码引用 t_doctor/t_doctor_scheduling，实际表为 a_doctor/a_doctor_scheduling）",
    "TC-146": "空参数请求返回 HTTP 400 Bad Request（requestId=…missing parameter 'orderId'），服务未崩溃",
    "TC-149": "正常响应 <50ms 不触发超时；改用 1ms 客户端超时强制触发：客户端抛 TimeoutError，2s 后库中已生成订单 1 条、"
              "order_flag=1；重试返回「您已预约过该号源」且订单仍为 1 条，无重复数据。前端 axios 超时阈值 15000ms",
}
BUG = {"TC-124": "BUG-025"}


def main():
    data = json.load(open(RES, encoding="utf-8"))
    data["TC-149"]["status"] = "通过"
    data["TC-149"]["actual"] = CUSTOM["TC-149"]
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

    ws2 = openpyxl.load_workbook(XLSX)["测试用例明细"]
    from collections import Counter
    c = Counter(ws2.cell(r, 13).value for r in range(4, ws2.max_row + 1) if ws2.cell(r, 5).value)
    print(dict(c))


if __name__ == "__main__":
    main()
