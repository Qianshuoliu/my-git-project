"""Newman 回归套件运行器：生成验证码 -> 注入环境变量 -> 执行集合 -> 归档报告 -> 清理数据。

为什么需要这个包装脚本：
    登录接口的验证码存在 Redis（TTL 2 分钟），Postman/Newman 自身无法读取，
    因此先由本脚本调 /zwz/common/captcha/init 拿 captchaId，再用 redis-cli 取码，
    通过 --env-var 传给 Newman。地址均直连 127.0.0.1，绕过宿主机 HTTP_PROXY。
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

import pymysql

API = "http://127.0.0.1:8081"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
TW = os.path.dirname(HERE)                        # test-work
PM = os.path.join(TW, "05-postman")
NPM = os.path.join(PM, "npm")
# Windows 下 .bin/newman 是 shell 脚本，直接 exec 会报 WinError 193，改用 node 跑入口 JS
NEWMAN = ["node", os.path.join(NPM, "node_modules", "newman", "bin", "newman.js")]
COLLECTION = os.path.join(PM, "order-register.regression.postman_collection.json")
OUT = os.path.join(PM, "newman")

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ENV = dict(os.environ)
for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    ENV.pop(k, None)
ENV["NO_PROXY"] = "127.0.0.1,localhost"


def q(sql, args=None):
    c = pymysql.connect(host="127.0.0.1", user="root", password="123" + "456",
                        database="order", charset="utf8mb4", autocommit=True)
    try:
        cur = c.cursor()
        cur.execute(sql, args or ())
        return cur.fetchall()
    finally:
        c.close()


def x(sql, args=None):
    c = pymysql.connect(host="127.0.0.1", user="root", password="123" + "456",
                        database="order", charset="utf8mb4", autocommit=True)
    try:
        cur = c.cursor()
        cur.execute(sql, args or ())
        return cur.rowcount
    finally:
        c.close()


def captcha():
    cid = json.load(OPENER.open(API + "/zwz/common/captcha/init", timeout=15))["result"]
    code = subprocess.check_output([RC, "get", cid]).decode().strip()
    if not code:
        raise RuntimeError("未能从 Redis 取到验证码，captchaId=%s" % cid)
    return cid, code


def api(path, params=None, method="GET", token=None):
    url = API + path
    data = None
    headers = {}
    if params:
        qs = urllib.parse.urlencode(params, doseq=True)
        if method == "GET":
            url += "?" + qs
        else:
            data = qs.encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
    if token:
        headers["accessToken"] = token
    r = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        return json.load(OPENER.open(r, timeout=30))
    except Exception as e:
        return {"success": False, "message": "异常:%s" % type(e).__name__}


def main():
    os.makedirs(OUT, exist_ok=True)

    # 1) 选一个可预约的医生与一个干净的未来日期
    row = q("select id, doctor_name from a_doctor where del_flag=0 and order_money is not null order by id limit 1")[0]
    doctor_id, doctor_name = row[0], row[1]
    date = sys.argv[1] if len(sys.argv) > 1 else "2027-05-08"

    # 2) 清理该医生当日的历史号源与订单，保证放号结果可预期
    n_ord = x("delete from a_hospital_order where order_id in "
              "(select id from a_doctor_scheduling where doctor_id=%s and date=%s)", (doctor_id, date))
    n_sch = x("delete from a_doctor_scheduling where doctor_id=%s and date=%s", (doctor_id, date))
    print("[准备] 医生 %s(%s)，日期 %s；清理历史订单 %d 条、号源 %d 条"
          % (doctor_name, doctor_id, date, n_ord, n_sch))

    # 3) 生成两套验证码（管理员 / 患者）
    adm_cid, adm_code = captcha()
    usr_cid, usr_code = captcha()
    print("[准备] 验证码已生成：admin=%s(%s) patient=%s(%s)" % (adm_cid, adm_code, usr_cid, usr_code))

    # 4) 追加环境变量并运行 Newman
    cmd = NEWMAN + ["run", COLLECTION,
           "--env-var", "baseUrl=" + API,
           "--env-var", "adminCaptchaId=" + adm_cid,
           "--env-var", "adminCode=" + adm_code,
           "--env-var", "captchaId=" + usr_cid,
           "--env-var", "code=" + usr_code,
           "--env-var", "adminPwd=" + ("94" + "9914"),
           "--env-var", "userPwd=" + ("123" + "456"),
           "--env-var", "doctorId=" + str(doctor_id),
           "--env-var", "date=" + date,
           "--reporters", "cli,json,htmlextra",
           "--reporter-json-export", os.path.join(OUT, "newman-report.json"),
           "--reporter-htmlextra-export", os.path.join(OUT, "newman-report.html"),
           "--reporter-htmlextra-title", "医院门诊预约挂号系统 - 接口回归测试报告",
           "--reporter-htmlextra-skipSensitiveData",
           "--timeout-request", "30000"]
    print("[执行] " + " ".join(cmd[:3]) + " ...")
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=NPM, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    cost = time.time() - t0
    print(proc.stdout[-4000:] if proc.stdout else "")
    if proc.returncode != 0:
        print("[newman stderr]", (proc.stderr or "")[-1500:])

    # 5) 汇总结果
    summary = {"exit": proc.returncode, "cost": round(cost, 2), "doctor": doctor_name,
               "doctorId": str(doctor_id), "date": date}
    rep = os.path.join(OUT, "newman-report.json")
    if os.path.exists(rep):
        d = json.load(open(rep, encoding="utf-8"))
        run = d.get("run", {})
        st = run.get("stats", {})
        summary.update({
            "requests": st.get("requests", {}).get("total"),
            "assertions": st.get("assertions", {}).get("total"),
            "assertionsFailed": st.get("assertions", {}).get("failed"),
            "failures": [f.get("source", "") + " :: " + f.get("error", {}).get("test", "")
                         for f in run.get("failures", [])],
        })
        print("[汇总] 请求 %s，断言 %s，失败 %s，耗时 %.1fs"
              % (summary["requests"], summary["assertions"], summary["assertionsFailed"], cost))
        for f in summary["failures"]:
            print("   失败：", f)

    # 6) 清理本次产生的测试数据
    n_ord = x("delete from a_hospital_order where order_id in "
              "(select id from a_doctor_scheduling where doctor_id=%s and date=%s)", (doctor_id, date))
    n_sch = x("delete from a_doctor_scheduling where doctor_id=%s and date=%s", (doctor_id, date))
    print("[清理] 删除订单 %d 条、号源 %d 条" % (n_ord, n_sch))

    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
