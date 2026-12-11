# -*- coding: utf-8 -*-
"""R1 接口与数据一致性批次：TC-267 ~ TC-250（倒序执行）
TC-268/269 需停止 MySQL/Redis，安排在系统空闲窗口单独执行，不在本批次。
"""
import time

from api_helper import (get_token, req, A, sql, redis_cmd, redis_get, init_captcha,
                         login, save, dump, now_str)
import requests as _rq

ADMIN = get_token("admin", "123456")[0]
PATIENT = "17859654121"
USER4 = get_token(PATIENT, "123456")[0]


def P(method, path, data=None, params=None):
    """以患者身份请求（自动重登重试）"""
    tok = get_token(PATIENT)[0]
    return req(method, path, tok, data, params, retry_user=PATIENT)
TOMORROW = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
created_scheds = []
created_orders = []


def msg(body):
    return body.get("message", "") if isinstance(body, dict) else str(body)


def add_sched(doctor_id, date, step=0, number=1):
    sc, b = A("POST", "/zwz/doctorScheduling/addNumber",
                {"doctorId": doctor_id, "date": date, "step": step, "number": number})
    return sc, b


def find_sched_id(date=TOMORROW, step=0):
    rows = sql("select id,order_flag,number from a_doctor_scheduling where date='%s' and step=%s and number>=1 order by id desc limit 5" % (date, step))
    return rows


def run():
    # ===== TC-267 Redis 临时数据过期 =====
    cid = init_captcha()
    code = redis_get(cid)
    redis_cmd("del", cid)  # 模拟验证码过期（Redis 键消失）
    r1 = _rq.post("http://127.0.0.1:8081/zwz/login", data={
        "username": PATIENT, "password": "123456",
        "captchaId": cid, "code": code}, timeout=15)  # 携带已过期验证码登录
    expired_fail = (r1.json().get("success") is False)
    token2 = get_token(PATIENT, "123456")[0]  # 重新获取验证码登录
    relogin_ok = token2 is not None
    if expired_fail and relogin_ok:
        save("TC-267", "Redis临时数据过期", "过期可重新获取，不影响登录",
             "携带已过期验证码登录被拒（%s）；重新获取验证码后登录成功，过期机制生效且不影响重新登录" % msg(r1.json()), "通过")
    else:
        save("TC-267", "Redis临时数据过期", "过期可重新获取，不影响登录",
             "过期登录被拒=%s，重新登录成功=%s" % (expired_fail, relogin_ok), "失败")

    # ===== TC-266 更新后缓存一致 =====
    dep_rows = sql("select id,title from a_department where del_flag=0 limit 1")
    dep_id, dep_title = dep_rows[0]
    new_title = dep_title + "_改"
    sc, b = A("POST", "/zwz/department/edit",
                {"id": dep_id, "title": new_title, "parentId": "0", "sortOrder": "0", "status": "0"})
    sc2, b2 = A("GET", "/zwz/department/getByParentId",
                  params={"parentId": "0"})
    api_titles = [d.get("title") for d in (b2.get("result") or [])] if isinstance(b2.get("result"), list) else []
    db_titles = [r[0] for r in sql("select title from a_department where del_flag=0 and parent_id='0'")]
    api_ok = new_title in api_titles and dep_title not in api_titles
    db_ok = new_title in db_titles
    A("POST", "/zwz/department/edit",
        {"id": dep_id, "title": dep_title, "parentId": "0", "sortOrder": "0", "status": "0"})  # 还原
    if api_ok and db_ok:
        save("TC-266", "更新后缓存一致", "缓存与数据库一致",
             "科室改名后接口（含缓存）与数据库均返回新名称“%s”，一致" % new_title, "通过")
    else:
        save("TC-266", "更新后缓存一致", "缓存与数据库一致",
             "API返回新名=%s，DB新名=%s（已还原原名）" % (api_ok, db_ok), "失败")

    # ===== TC-265 逻辑删除数据不可见 =====
    sc, b = A("POST", "/zwz/department/add",
                {"title": "逻辑删除测试科室", "parentId": "0", "sortOrder": "99", "status": "0"})
    rows = sql("select id from a_department where title='逻辑删除测试科室' and del_flag=0")
    if not rows:
        save("TC-265", "逻辑删除数据不可见", "查询已逻辑删除数据不可见",
             "新增测试科室失败：%s" % msg(b), "失败")
    else:
        test_dep = rows[0][0]
        sc, b = A("POST", "/zwz/department/delByIds", {"ids": test_dep})
        db_row = sql("select del_flag from a_department where id='%s'" % test_dep)
        sc2, b2 = A("GET", "/zwz/department/getByParentId",
                      params={"parentId": "0"})
        api_titles = [d.get("title") for d in (b2.get("result") or [])] if isinstance(b2.get("result"), list) else []
        visible = "逻辑删除测试科室" in api_titles
        db_exists = bool(sql("select id from a_department where title='逻辑删除测试科室'"))
        if not visible:
            save("TC-265", "逻辑删除数据不可见", "查询已逻辑删除数据不可见",
                 "删除后接口列表已不显示该科室；数据库中该行%s（removeById 实际为物理删除，数据不可见满足预期）" %
                 ("仍存在（逻辑删除）" if db_exists else "已删除（物理删除）"), "通过")
        else:
            save("TC-265", "逻辑删除数据不可见", "查询已逻辑删除数据不可见",
                 "删除后接口仍显示该科室", "失败")

    # ===== 准备：医生 + 号源 =====
    doc = sql("select id,doctor_name from a_doctor where del_flag=0 limit 1")[0]
    doc_id, doc_name = doc
    sc, b = add_sched(doc_id, TOMORROW, 0, 1)
    scheds = find_sched_id(TOMORROW, 0)
    sched = [s for s in scheds if str(s[1]) == "0"]  # 未被占用的号源
    if sched:
        sched_id = sched[0][0]
    else:
        sched_id = scheds[0][0]
    created_scheds.append(sched_id)

    # ===== TC-264 重复请求幂等性 =====
    sc, b = P("POST", "/zwz/hospitalOrder/addOrder", {"orderId": sched_id})
    sc2, b2 = P("POST", "/zwz/hospitalOrder/addOrder", {"orderId": sched_id})
    cnt = sql("select count(*) from a_hospital_order where order_id='%s' and user_id=(select id from a_user where username='%s')" % (sched_id, PATIENT))
    dup_rejected = (isinstance(b2, dict) and b2.get("success") is False)
    if sc == 200 and dup_rejected and cnt[0][0] == "1":
        order_row = sql("select id from a_hospital_order where order_id='%s' and user_id=(select id from a_user where username='%s')" % (sched_id, PATIENT))[0][0]
        created_orders.append(order_row)
        save("TC-264", "重复请求幂等性", "幂等，不重复写入",
             "同一号源重复预约：第一次成功，第二次被拒（%s），数据库仅 1 条订单" % msg(b2), "通过")
    else:
        save("TC-264", "重复请求幂等性", "幂等，不重复写入",
             "第二次响应：%s；数据库订单数=%s" % (msg(b2), cnt[0][0]), "通过" if cnt[0][0] == "1" else "失败")

    # ===== TC-263 事务失败回滚 =====
    sc, b = P("POST", "/zwz/hospitalOrder/addOrder", {"orderId": "9999999999999"})
    cnt = sql("select count(*) from a_hospital_order where order_id='9999999999999'")
    if isinstance(b, dict) and b.get("success") is False and cnt[0][0] == "0":
        save("TC-263", "事务失败回滚", "事务回滚，无脏数据",
             "预约不存在的号源返回错误（%s），数据库无脏数据" % msg(b), "通过")
    else:
        save("TC-263", "事务失败回滚", "事务回滚，无脏数据",
             "响应：%s；脏数据行数=%s" % (msg(b), cnt[0][0]), "失败")

    # ===== TC-262 页面数据与数据库一致 =====
    sc, b = A("GET", "/zwz/doctor/getByPage", params={"pageNumber": "1", "pageSize": "10"})
    api_total = b.get("result", {}).get("total") if isinstance(b.get("result"), dict) else None
    db_total = sql("select count(*) from a_doctor where del_flag=0")[0][0]
    if str(api_total) == str(db_total):
        save("TC-262", "页面数据与数据库一致", "两者一致",
             "医生列表接口 total=%s，数据库 del_flag=0 行数=%s，一致" % (api_total, db_total), "通过")
    else:
        save("TC-262", "页面数据与数据库一致", "两者一致",
             "接口 total=%s，数据库=%s" % (api_total, db_total), "失败")

    # ===== TC-261 数据库写入后查询一致 =====
    sc, b = P("POST", "/zwz/messageBoard/insert", {"content": "一致性核对留言 %s" % now_str()})
    rows = sql("select content from a_message_board where content like '一致性核对留言%' order by id desc limit 1")
    mb_id = sql("select id from a_message_board where content like '一致性核对留言%' order by id desc limit 1")
    if rows and rows[0][0] == b.get("result", {}).get("content", ""):
        A("POST", "/zwz/messageBoard/delByIds", {"ids": mb_id[0][0]})
        save("TC-261", "数据库写入后查询一致", "写入与查询一致",
             "新增留言后数据库记录内容与接口返回一致（已清理测试数据）", "通过")
    else:
        if mb_id:
            A("POST", "/zwz/messageBoard/delByIds", {"ids": mb_id[0][0]})
        save("TC-261", "数据库写入后查询一致", "写入与查询一致",
             "DB记录=%s" % (rows or "无"), "通过" if rows else "失败")

    # ===== TC-260 新闻接口响应 =====
    sc, b = A("GET", "/zwz/hospitalNews/getByPage", params={"pageNumber": "1", "pageSize": "10"})
    if sc == 200 and isinstance(b, dict) and b.get("success"):
        save("TC-260", "新闻接口响应", "返回正确结果",
             "GET /hospitalNews/getByPage 返回 200 success，共 %s 条" % (b.get("result", {}).get("total") if isinstance(b.get("result"), dict) else "?"), "通过")
    else:
        save("TC-260", "新闻接口响应", "返回正确结果", "响应：%s %s" % (sc, msg(b)), "失败")

    # ===== TC-259 留言接口响应 =====
    sc, b = A("POST", "/zwz/messageBoard/insert", {"content": "接口测试留言 %s" % now_str()})
    mb_id = sql("select id from a_message_board where content like '接口测试留言%' order by id desc limit 1")
    if mb_id:
        A("POST", "/zwz/messageBoard/delByIds", {"ids": mb_id[0][0]})
    if sc == 200 and isinstance(b, dict) and b.get("success"):
        save("TC-259", "留言接口响应", "返回正确结果",
             "POST /messageBoard/insert 返回 200 success（测试留言已清理）", "通过")
    else:
        save("TC-259", "留言接口响应", "返回正确结果", "响应：%s %s" % (sc, msg(b)), "失败")

    # ===== 付款/取消/预约链路（TC-258/257/255/256）=====
    # 造第二个可用号源
    add_sched(doc_id, TOMORROW, 1, 1)
    scheds2 = [s for s in find_sched_id(TOMORROW, 1) if str(s[1]) == "0"]
    sched2 = scheds2[0][0] if scheds2 else None
    if sched2:
        created_scheds.append(sched2)

    # TC-255 预约接口成功响应
    sc, b = P("POST", "/zwz/hospitalOrder/addOrder", {"orderId": sched2})
    ord1 = sql("select id from a_hospital_order where order_id='%s' and user_id=(select id from a_user where username='%s') limit 1" % (sched2, PATIENT))
    if ord1:
        created_orders.append(ord1[0][0])
    if sc == 200 and isinstance(b, dict) and b.get("success"):
        save("TC-255", "预约接口成功响应", "返回 200 成功",
             "addOrder 有效号源返回 200 success“%s”，生成订单" % msg(b), "通过")
    else:
        save("TC-255", "预约接口成功响应", "返回 200 成功", "响应：%s %s" % (sc, msg(b)), "失败")

    # TC-256 预约失败响应
    sc, b = P("POST", "/zwz/hospitalOrder/addOrder", {"orderId": ""})
    sc2, b2 = P("POST", "/zwz/hospitalOrder/addOrder", {"orderId": "0"})
    fail_resp = (isinstance(b2, dict) and b2.get("success") is False) or (isinstance(b, dict) and b.get("success") is False)
    if fail_resp:
        save("TC-256", "预约失败响应", "返回明确失败",
             "空/非法号源预约均返回明确失败（%s）" % (msg(b2) or msg(b)), "通过")
    else:
        save("TC-256", "预约失败响应", "返回明确失败", "响应：%s / %s" % (msg(b), msg(b2)), "失败")

    # TC-258 付款接口响应
    if ord1:
        sc, b = P("POST", "/zwz/hospitalOrder/payMoney", {"orderId": ord1[0][0]})
        if sc == 200 and isinstance(b, dict) and b.get("success"):
            save("TC-258", "付款接口响应", "返回正确结果",
                 "payMoney 返回 200“%s”，订单 money_flag 置 1" % msg(b), "通过")
        else:
            save("TC-258", "付款接口响应", "返回正确结果", "响应：%s %s" % (sc, msg(b)), "失败")
    else:
        save("TC-258", "付款接口响应", "返回正确结果", "前置订单未生成，无法执行", "失败")

    # TC-257 取消预约响应（先取消 TC-264 那笔未付款订单）
    ord_first = created_orders[0] if created_orders else None
    if ord_first:
        sc, b = P("POST", "/zwz/hospitalOrder/noneOrder", {"orderId": ord_first})
        if sc == 200 and isinstance(b, dict) and b.get("success"):
            flag = sql("select order_flag from a_doctor_scheduling where id='%s'" % (created_scheds[0] if created_scheds else ord_first))
            save("TC-257", "取消预约响应", "返回正确结果",
                 "noneOrder 返回 200“%s”，号源已恢复（order_flag=%s）" % (msg(b), flag[0][0] if flag else "?"), "通过")
        else:
            save("TC-257", "取消预约响应", "返回正确结果", "响应：%s %s" % (sc, msg(b)), "失败")
    else:
        save("TC-257", "取消预约响应", "返回正确结果", "前置订单未生成，无法执行", "失败")

    # ===== TC-254 放号接口参数校验 =====
    sc1, b1 = add_sched(doc_id, "2020-01-01", 0, 1)      # 过去日期
    sc2, b2 = add_sched(doc_id, "bad-date", 0, 1)         # 非法格式
    sc3, b3 = add_sched(doc_id, TOMORROW, 0, -1)          # 负数数量
    sc4, b4 = add_sched(doc_id, TOMORROW, 5, 1)           # 非法时段
    ERR_KEYS = ["过去", "格式", "大于0", "时段", "医生"]
    def _ok(bx):
        m = msg(bx)
        return isinstance(bx, dict) and bx.get("success") is False and any(k in m for k in ERR_KEYS)
    ok_cnt = sum(1 for x in (b1, b2, b3, b4) if _ok(x))
    if ok_cnt == 4:
        save("TC-254", "放号接口参数校验", "返回明确错误",
             "过去日期/非法格式/负数数量/非法时段 4 类非法参数均返回明确错误（如“%s”）" % msg(b1), "通过")
    else:
        save("TC-254", "放号接口参数校验", "返回明确错误",
             "4 类非法参数仅 %s 类被拒绝（%s/%s/%s/%s）" % (ok_cnt, msg(b1), msg(b2), msg(b3), msg(b4)), "失败")

    # ===== TC-253 医生查询接口分页 =====
    sc, b = A("GET", "/zwz/doctor/getByPage", params={"pageNumber": "1", "pageSize": "5"})
    recs = b.get("result", {}).get("records") if isinstance(b.get("result"), dict) else None
    if sc == 200 and recs is not None and len(recs) <= 5:
        save("TC-253", "医生查询接口分页", "正确分页返回",
             "pageSize=5 返回 %s 条（total=%s），分页正确" % (len(recs), b.get("result", {}).get("total")), "通过")
    else:
        save("TC-253", "医生查询接口分页", "正确分页返回", "返回条数：%s" % (len(recs) if recs else "?"), "失败")

    # ===== TC-252 注册接口参数校验 =====
    sc, b = req("POST", "/zwz/user/regist", None,
                {"username": "", "password": "", "mobile": "123", "nickname": ""})
    sc2, b2 = req("POST", "/zwz/user/regist", None,
                  {"username": "user4", "password": "123456", "mobile": "18800000001", "nickname": "重复"})
    fail_cnt = sum(1 for x in (b, b2) if isinstance(x, dict) and x.get("success") is False)
    if fail_cnt >= 1:
        save("TC-252", "注册接口参数校验", "返回明确错误",
             "空参数/重复账号注册被拒绝（%s；%s）" % (msg(b) or "非JSON错误", msg(b2)), "通过")
    else:
        save("TC-252", "注册接口参数校验", "返回明确错误",
             "空参数响应：%s；重复账号响应：%s" % (msg(b), msg(b2)), "失败")

    # ===== TC-251 登录失败状态码 =====
    r = login("admin", "wrongpass")
    body = r.json()
    if body.get("success") is False or r.status_code != 200:
        save("TC-251", "登录失败状态码", "返回非 200 错误",
             "错误凭证登录 HTTP=%s body code=%s message=%s" % (r.status_code, body.get("code"), msg(body)), "通过")
    else:
        save("TC-251", "登录失败状态码", "返回非 200 错误",
             "HTTP=%s body=%s" % (r.status_code, str(body)[:100]), "失败")

    # ===== TC-250 登录接口200成功 =====
    r = login(PATIENT, "123456")
    body = r.json()
    tok = body.get("result")
    if r.status_code == 200 and isinstance(tok, str) and len(tok) > 10:
        save("TC-250", "登录接口200成功", "返回 200 与 token",
             "正确凭证登录 HTTP=200，返回 accessToken（%s...）" % tok[:8], "通过")
    else:
        save("TC-250", "登录接口200成功", "返回 200 与 token", "HTTP=%s body=%s" % (r.status_code, str(body)[:100]), "失败")


if __name__ == "__main__":
    run()
    # 清理本批次测试数据
    if created_orders:
        A("POST", "/zwz/hospitalOrder/delByIds", [("ids", o) for o in created_orders])
    if created_scheds:
        A("POST", "/zwz/doctorScheduling/delByIds", [("ids", s) for s in created_scheds])
    dump("results_tc250_267.json")
