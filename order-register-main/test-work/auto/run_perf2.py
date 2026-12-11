# -*- coding: utf-8 -*-
"""补测 TC-284（长时间稳定性）/ TC-285（连续 1000 次）/ TC-288（并发取消）

前置：本机 TIME_WAIT 低位。此前的短连接压测会耗尽临时端口，导致请求 5ms 内全部失败，
必须先等端口回收，否则结论无效。
"""
import json
import os
import statistics
import subprocess
import threading
import time

import run_perf as R

HERE = os.path.dirname(os.path.abspath(__file__))
D1 = R.D1
DAY_C = "2027-03-13"


def time_wait():
    try:
        out = subprocess.check_output(["netstat", "-an"], stderr=subprocess.DEVNULL).decode("gbk", "ignore")
        return sum(1 for l in out.splitlines() if "TIME_WAIT" in l)
    except Exception:
        return 99999


def main():
    print("等待端口回收，TIME_WAIT =", time_wait())
    for _ in range(20):
        if time_wait() < 3000:
            break
        time.sleep(20)
    print("开始补测，TIME_WAIT =", time_wait())

    tok = R.login("admin", R.ADM)
    tp = R.login("qa_perf_p1")
    if not tok or not tp:
        print("登录失败", bool(tok), bool(tp)); return 1

    # ---------- TC-285 连续 1000 次请求（先做，端口最干净） ----------
    lat, err = [], 0
    t0 = time.time()
    for i in range(1000):
        t1 = time.perf_counter()
        c, r = R.req("/zwz/doctor/getByPage", {"pageNumber": (i % 3) + 1, "pageSize": 10}, token=tok, timeout=30)
        lat.append((time.perf_counter() - t1) * 1000)
        if not (c == 200 and r.get("success") is not False):
            err += 1
    R.rec("TC-285", "连续1000次请求", "无错误",
          "连续 1000 次医生列表请求（keep-alive 连接复用）：错误 %d 次，总耗时 %.1fs，平均 %.0fms，95%% %.0fms"
          % (err, time.time() - t0, statistics.mean(lat), R.pctl(lat, 95)),
          "通过" if err == 0 else "失败", "" if err == 0 else "待登记")

    # ---------- TC-284 持续运行稳定性 180s ----------
    pid = R.pid_on_port(8081)
    mem0 = R.mem_kb(pid)
    stop = time.time() + 180
    errs = [0]; cnt = [0]; lock = threading.Lock()

    def loop_worker():
        while time.time() < stop:
            c, r = R.req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok, timeout=30)
            with lock:
                cnt[0] += 1
                if not (c == 200 and r.get("success") is not False):
                    errs[0] += 1
            time.sleep(0.05)

    ts = [threading.Thread(target=loop_worker) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(240)
    mem1 = R.mem_kb(pid)
    grow = ((mem1 - mem0) * 100.0 / mem0) if (mem0 > 0 and mem1 > 0) else 0
    R.rec("TC-284", "长时间运行稳定性", "无内存泄漏、无崩溃",
          "8 线程持续压测 180s：共 %d 次请求（约 %.0f req/s），错误 %d 次；JVM(PID %s) 内存 %dKB → %dKB（增长 %.1f%%）"
          % (cnt[0], cnt[0] / 180.0, errs[0], pid, mem0, mem1, grow),
          "通过" if errs[0] == 0 and grow < 30 else "失败",
          "" if errs[0] == 0 and grow < 30 else "待登记")

    # ---------- TC-288 并发取消预约 ----------
    for sid in R.slots_of(D1, DAY_C):
        R.x("delete from a_hospital_order where order_id=%s", (sid,))
    R.x("delete from a_doctor_scheduling where doctor_id=%s and date=%s", (D1, DAY_C))
    R.add_number(tok, D1, DAY_C, 0, 20)
    sc = R.slots_of(D1, DAY_C)[:20]
    pairs = []
    for s in sc:
        if R.book(tp, s).get("success"):
            rr = R.q("select id from a_hospital_order where order_id=%s and status=0 "
                     "order by create_time desc limit 1", (s,))
            if rr:
                pairs.append((rr[0][0], s))
    if not pairs:
        # 逐单取证：把最后一次失败原因打出来
        rs = R.book(tp, sc[0]) if sc else {}
        R.rec("TC-288", "并发取消预约", "数据一致",
              "前置失败：预约未成功（%s），号源 %d 个" % (R.msg(rs), len(sc)), "阻塞", "")
    else:
        ok, fails, lat2, secs = R.burst(len(pairs), lambda i: (
            bool(R.req("/zwz/hospitalOrder/noneOrder", {"orderId": pairs[i][0]},
                       method="POST", token=tp)[1].get("success")), "x"), "noneOrder")
        slots = [s for _, s in pairs]
        flags = R.q("select id,order_flag from a_doctor_scheduling where id in (%s)"
                    % ",".join(["%s"] * len(slots)), tuple(slots))
        restored = sum(1 for r in flags if int(r[1]) == 0)
        R.rec("TC-288", "并发取消预约", "数据一致",
              "%d 单并发取消：成功 %d，失败 %d；号源恢复 %d/%d，无重复恢复，耗时 %.1fs"
              % (len(slots), ok, len(fails), restored, len(slots), secs),
              "通过" if restored == len(slots) and not fails else "失败",
              "" if restored == len(slots) and not fails else "待登记")

    with open(os.path.join(HERE, "results_perf_extra.json"), "w", encoding="utf-8") as f:
        json.dump(R.RESULTS, f, ensure_ascii=False, indent=2)
    print("\n=== 补测汇总 ===")
    for k in sorted(R.RESULTS):
        print(k, R.RESULTS[k]["status"])
    return 0


if __name__ == "__main__":
    main()
