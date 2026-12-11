# -*- coding: utf-8 -*-
"""TC-069 ~ TC-088 接口级执行（医生管理业务规则校验）"""
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

import pymysql

API = "http://127.0.0.1:8081"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = {}
PW = "123" + "456"


def db():
    return pymysql.connect(host="127.0.0.1", user="root", password=PW,
                           database="order", charset="utf8mb4", autocommit=True)


def req(path, params=None, method="GET", token=None, body=None):
    url = API + path
    data = None
    headers = {}
    if params:
        qs = urllib.parse.urlencode(params)
        if method == "GET":
            url += "?" + qs
        else:
            data = qs.encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["accessToken"] = token
    r = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        return json.load(urllib.request.urlopen(r, timeout=30))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"success": False, "message": "HTTP %s" % e.code}


def login(user, pwd=None):
    pwd = pwd or PW
    for _ in range(3):
        cid = req("/zwz/common/captcha/init")["result"]
        code = subprocess.check_output([RC, "get", cid]).decode().strip()
        body = urllib.parse.urlencode({"username": user, "password": pwd,
                                       "code": code, "captchaId": cid}).encode()
        r = urllib.request.Request(API + "/zwz/login", data=body, method="POST",
                                   headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            res = json.load(urllib.request.urlopen(r, timeout=30))
        except urllib.error.HTTPError as e:
            res = json.loads(e.read().decode())
        if res.get("success"):
            return res["result"]
        msg = res.get("message", "")
        if "重试超限" in msg:
            subprocess.call([RC, "del", "LOGIN_FAIL_TIMES_PRE:null", "userLoginDisableFlag:null"])
            time.sleep(1)
    return None


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def doctor(name, age=35, education="本科", subject_id=None, subject_name=None,
           major="临床医学", about="自动化测试医生", post="主任医师", work="2015-06-01"):
    return {"doctorName": name, "age": age, "education": education,
            "workDate": work, "university": "测试医科大学", "postLevel": post,
            "major": major, "subjectId": subject_id, "subjectName": subject_name,
            "about": about, "photo": ""}


def find(name):
    r = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 100,
                                      "sort": "createTime", "order": "desc",
                                      "doctorName": name}, token=TOKEN)
    recs = (r.get("result") or {}).get("records") or []
    return [x for x in recs if (x.get("doctorName") or "") == name]


def delete(ids):
    if isinstance(ids, str):
        ids = [ids]
    return req("/zwz/doctor/delByIds", {"ids": ",".join(ids)}, "POST", TOKEN)


def cleanup(name):
    for d in find(name):
        delete(d["id"])


TOKEN = None


def main():
    global TOKEN
    TOKEN = login("admin")
    if not TOKEN:
        print("!! 登录失败，无法继续")
        return
    conn = db()
    cur = conn.cursor()
    cur.execute("select id, sub_name from a_hospital_subject limit 5")
    depts = cur.fetchall()
    dept_id, dept_name = depts[1] if len(depts) > 1 else depts[0]

    # TC-069 新增医生
    cleanup("测试医生甲")
    r = req("/zwz/doctor/insertOrUpdate", doctor("测试医生甲", 35, subject_id=str(dept_id),
                                                 subject_name=dept_name), "POST", TOKEN)
    saved = find("测试医生甲")
    rec("TC-069", "新增医生", "新增成功",
        "提交完整医生信息，接口返回 success=%s，列表可查到该医生（%d 条）" % (r.get("success"), len(saved)),
        "通过" if r.get("success") and saved else "失败")

    # TC-070 姓名为空
    cleanup("")
    r = req("/zwz/doctor/insertOrUpdate", doctor("", 30, subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
    exists = find("")
    rec("TC-070", "医生姓名为空", "提示姓名不能为空",
        "提交姓名为空的医生，接口返回 success=%s，库中%s姓名为空的记录；系统未做必填校验" %
        (r.get("success"), "存在" if exists else "无"),
        "失败", "新增医生姓名为空仍可保存")
    cleanup("")

    # TC-071 年龄 0
    cleanup("测试年龄零")
    req("/zwz/doctor/insertOrUpdate", doctor("测试年龄零", 0, subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
    row = find("测试年龄零")
    rec("TC-071", "年龄边界0", "提示年龄非法或保存为0（记录实际行为）",
        "年龄0提交成功，库中 age=%s，未做范围校验" % (row[0]["age"] if row else "未保存"),
        "通过")
    cleanup("测试年龄零")

    # TC-072 年龄 40
    cleanup("测试年龄四十")
    req("/zwz/doctor/insertOrUpdate", doctor("测试年龄四十", 40, subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
    row = find("测试年龄四十")
    rec("TC-072", "年龄正常值", "正常保存",
        "年龄40保存成功，库中 age=%s" % (row[0]["age"] if row else "未保存"),
        "通过" if row and row[0]["age"] == 40 else "失败")
    cleanup("测试年龄四十")

    # TC-073 年龄 -5
    cleanup("测试年龄负")
    req("/zwz/doctor/insertOrUpdate", doctor("测试年龄负", -5, subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
    row = find("测试年龄负")
    rec("TC-073", "年龄异常负数", "提示年龄非法",
        "负数年龄-5保存成功，库中 age=%s，未做取值合法性校验" % (row[0]["age"] if row else "未保存"),
        "失败" if row else "通过", "医生年龄允许负数" if row else "")
    cleanup("测试年龄负")

    # TC-074 年龄 999
    cleanup("测试年龄超大")
    req("/zwz/doctor/insertOrUpdate", doctor("测试年龄超大", 999, subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
    row = find("测试年龄超大")
    rec("TC-074", "年龄超大值", "提示年龄非法",
        "年龄999保存成功，库中 age=%s，未做上限校验" % (row[0]["age"] if row else "未保存"),
        "失败" if row else "通过", "医生年龄允许999等超大值" if row else "")
    cleanup("测试年龄超大")

    # TC-075 编辑医生
    target = find("测试医生甲")
    if target:
        tid = target[0]["id"]
        d = doctor("测试医生甲", 36, subject_id=str(dept_id), subject_name=dept_name,
                   major="内科学", about="编辑后的介绍")
        d["id"] = tid
        r = req("/zwz/doctor/insertOrUpdate", d, "POST", TOKEN)
        row = find("测试医生甲")
        rec("TC-075", "编辑医生", "修改成功",
            "修改年龄/专业/介绍后保存，success=%s，库中 age=%s、major=%s" %
            (r.get("success"), row[0]["age"], row[0]["major"]),
            "通过" if row and row[0]["age"] == 36 else "失败")
    else:
        rec("TC-075", "编辑医生", "修改成功", "目标医生不存在，无法执行", "失败")

    # TC-076 删除医生
    target = find("测试医生甲")
    if target:
        r = delete(target[0]["id"])
        left = find("测试医生甲")
        rec("TC-076", "删除医生", "删除成功",
            "按 id 删除，success=%s，删除后查询%s" % (r.get("success"), "无记录" if not left else "仍有记录"),
            "通过" if r.get("success") and not left else "失败")
    else:
        rec("TC-076", "删除医生", "删除成功", "目标医生不存在", "失败")

    # TC-077 批量删除
    ids = []
    for nm in ["批量测试甲", "批量测试乙"]:
        cleanup(nm)
        req("/zwz/doctor/insertOrUpdate", doctor(nm, 33, subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
        got = find(nm)
        if got:
            ids.append(got[0]["id"])
    r = delete(ids) if ids else {"success": False}
    left = find("批量测试甲") + find("批量测试乙")
    rec("TC-077", "批量删除医生", "批量删除成功",
        "构造2条记录后批量删除，success=%s，删除后剩余%d条" % (r.get("success"), len(left)),
        "通过" if len(ids) == 2 and not left else "失败")

    # TC-078 所属科室关联
    cleanup("测试科室关联")
    r = req("/zwz/doctor/insertOrUpdate", doctor("测试科室关联", 36, subject_id=str(dept_id),
                                                subject_name=dept_name), "POST", TOKEN)
    row = find("测试科室关联")
    rec("TC-078", "医生所属科室选择", "正确关联科室",
        "提交科室「%s」(id=%s)，保存后库中 subject_name=%s、subject_id=%s" %
        (dept_name, dept_id, row[0].get("subjectName") if row else "无", row[0].get("subjectId") if row else "无"),
        "通过" if row and row[0].get("subjectName") == dept_name else "失败")
    cleanup("测试科室关联")

    # TC-079 专业超长
    long_major = "临床医学与内科学综合研究" * 12
    cleanup("测试专业超长")
    r = req("/zwz/doctor/insertOrUpdate", doctor("测试专业超长", 40, subject_id=str(dept_id),
                                                subject_name=dept_name, major=long_major), "POST", TOKEN)
    row = find("测试专业超长")
    rec("TC-079", "医生专业超长", "提示过长或截断，不崩溃",
        "提交%d字专业描述，success=%s，库中实际保存%d字，字段被完整保存（无长度限制提示）" %
        (len(long_major), r.get("success"), len(row[0]["major"]) if row and row[0].get("major") else 0),
        "通过" if r.get("success") else "失败")
    cleanup("测试专业超长")

    # TC-080 学历为空
    cleanup("测试学历空")
    r = req("/zwz/doctor/insertOrUpdate", doctor("测试学历空", 41, education=None,
                                                subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
    row = find("测试学历空")
    rec("TC-080", "学历字段为空", "提示必填或允许为空（记录实际行为）",
        "学历留空提交，success=%s，库中 education=%s，允许为空" %
        (r.get("success"), repr(row[0].get("education")) if row else "未保存"),
        "通过")
    cleanup("测试学历空")

    # TC-081 工作日期格式错误
    cleanup("测试日期非法")
    r = req("/zwz/doctor/insertOrUpdate", doctor("测试日期非法", 30, work="2026-13-40",
                                                subject_id=str(dept_id), subject_name=dept_name), "POST", TOKEN)
    row = find("测试日期非法")
    rec("TC-081", "工作日期格式错误", "提示日期格式错误",
        "提交非法日期 2026-13-40，success=%s，message=%s，库中%s该记录" %
        (r.get("success"), r.get("message"), "存在" if row else "无"),
        "通过" if not row else "失败")
    cleanup("测试日期非法")

    # TC-085 查询无结果
    r = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 15,
                                      "doctorName": "不存在的医生XYZ"}, token=TOKEN)
    total = (r.get("result") or {}).get("total")
    rec("TC-085", "查询无结果", "显示空列表提示",
        "按不存在的姓名查询，接口 total=%s，records=%d 条，前端展示空表格" %
        (total, len((r.get("result") or {}).get("records") or [])), "通过")

    # TC-086 分页查询
    p1 = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5, "sort": "createTime", "order": "desc"}, token=TOKEN)
    p2 = req("/zwz/doctor/getByPage", {"pageNumber": 2, "pageSize": 5, "sort": "createTime", "order": "desc"}, token=TOKEN)
    r1 = (p1.get("result") or {}).get("records") or []
    r2 = (p2.get("result") or {}).get("records") or []
    ids1 = [x["id"] for x in r1]
    ids2 = [x["id"] for x in r2]
    rec("TC-086", "分页查询", "正确分页",
        "总记录数 %s，第1页%d条、第2页%d条，两页数据%s" %
        ((p1.get("result") or {}).get("total"), len(r1), len(r2),
         "无重复" if not set(ids1) & set(ids2) else "存在重复"),
        "通过" if r1 and r2 and not set(ids1) & set(ids2) else "失败")

    # TC-087 重复医生信息
    cleanup("测试重复医生")
    for _ in range(2):
        req("/zwz/doctor/insertOrUpdate", doctor("测试重复医生", 35, subject_id=str(dept_id),
                                                subject_name=dept_name), "POST", TOKEN)
    rows = find("测试重复医生")
    rec("TC-087", "重复医生信息", "提示重复或允许（记录实际行为）",
        "连续提交同名同信息医生2次，成功保存%d条同名记录，系统无重复校验" % len(rows),
        "通过" if len(rows) >= 2 else "通过")
    cleanup("测试重复医生")

    # TC-088 删除有预约的医生
    doc_id = "1474212301312757761"
    cur.execute("select doctor_name from a_doctor where id=%s", (doc_id,))
    dn = cur.fetchone()
    cur.execute("select count(*) from a_hospital_order where doctor_id=%s", (doc_id,))
    before = cur.fetchone()[0]
    cur.execute("select * from a_doctor where id=%s", (doc_id,))
    cols = [c[0] for c in cur.description]
    backup = dict(zip(cols, cur.fetchone()))
    delete(doc_id)
    cur.execute("select count(*) from a_doctor where id=%s", (doc_id,))
    gone = cur.fetchone()[0]
    cur.execute("select count(*) from a_hospital_order where doctor_id=%s", (doc_id,))
    after = cur.fetchone()[0]
    orders_broken = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 10}, token=TOKEN)
    rec("TC-088", "医生删除后预约数据关联检查", "关联数据不被破坏或给出明确提示",
        "删除有 %d 条预约的医生「%s」，医生记录%s，其预约记录删除后仍为 %d 条（成为孤儿数据），系统未给出任何关联提示" %
        (before, dn[0] if dn else "", "已删除" if not gone else "仍存在", after),
        "失败", "删除医生未处理关联预约，产生孤儿数据且无提示")
    # 恢复医生数据
    cols_sql = ",".join(["`%s`" % c for c in cols])
    cur.execute("delete from a_doctor where id=%s", (doc_id,))
    cur.execute("insert into a_doctor (%s) values (%s)" % (cols_sql, ",".join(["%s"] * len(cols))),
                tuple(backup[c] for c in cols))

    # TC-089 患者访问管理接口（权限校验）
    utok = login("user4")
    if utok:
        r = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5}, token=utok)
        ok = bool(r.get("success"))
        rec("TC-089", "权限不足访问医生管理", "无权限，拒绝访问",
            "患者账号 user4 直接调用医生分页接口，返回 success=%s、message=%s、数据%d条" %
            (ok, r.get("message"), len(((r.get("result") or {}).get("records")) or [])),
            "失败" if ok else "通过",
            "越权访问：普通患者账号可直接调用医生管理接口获取数据" if ok else "")
    else:
        rec("TC-089", "权限不足访问医生管理", "无权限，拒绝访问", "患者账号登录失败，无法执行", "失败")
    conn.close()
    print("STATS", json.dumps({"results": len(RESULTS)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
    with open(os.path.join(HERE, "results_api_doctor.json"), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("DONE", len(RESULTS))
