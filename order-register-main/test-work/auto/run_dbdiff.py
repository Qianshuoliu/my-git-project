"""数据库一致性核查：把「接口说成功」和「库里真的对」分开验证。

对应《总体测试方案》§8 阶段 8「数据一致性核对」的独立产出。
所有检查项只读，不修改数据。
"""
import json
import os

import pymysql

PW = "123" + "456"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results_dbdiff.json")


def q(sql, args=None):
    c = pymysql.connect(host="127.0.0.1", user="root", password=PW,
                        database="order", charset="utf8mb4", autocommit=True)
    try:
        cur = c.cursor()
        cur.execute(sql, args or ())
        return cur.fetchall()
    finally:
        c.close()


def one(sql, args=None):
    r = q(sql, args)
    return r[0][0] if r else None


CHECKS = []


def check(cid, name, sql, expect_zero=True, note=""):
    """expect_zero=True 表示「异常记录数应为 0」"""
    try:
        n = one(sql)
        ok = (n == 0) if expect_zero else True
        CHECKS.append({"id": cid, "name": name, "value": n, "pass": bool(ok),
                       "sql": " ".join(sql.split()), "note": note})
    except Exception as e:
        CHECKS.append({"id": cid, "name": name, "value": "ERR:" + str(e)[:80],
                       "pass": False, "sql": " ".join(sql.split()), "note": note})


# ---------- A. 订单 ↔ 号源 状态一致性（BUG-001 修复后应成立） ----------
check("DC-01", "已取消但号源仍被占用（status=1 且 order_flag=1）", """
    select count(*) from a_hospital_order o
    join a_doctor_scheduling s on s.id = o.order_id
    where o.status = 1 and s.order_flag = 1
""", note="取消应恢复号源；>0 说明 BUG-001 回退")

check("DC-02", "未取消但号源被释放（status=0 且 order_flag=0）", """
    select count(*) from a_hospital_order o
    join a_doctor_scheduling s on s.id = o.order_id
    where o.status = 0 and s.order_flag = 0
""", note=">0 说明订单在途却号源可被抢，存在重复预约风险")

check("DC-03", "同一号源存在多条在途订单（超卖残留）", """
    select count(*) from (
      select order_id from a_hospital_order where status = 0
      group by order_id having count(*) > 1
    ) t
""", note="BUG-002 修复后应恒为 0")

# ---------- B. 订单自身数据完整性 ----------
check("DC-04", "订单金额与医生挂号费不一致", """
    select count(*) from a_hospital_order o
    join a_doctor d on d.id = o.doctor_id
    where o.money_data <> d.order_money
""", note="金额应在下单时快照医生当时费用；不等需确认是否为调价历史")

check("DC-05", "孤儿订单（order_id 指向不存在的号源）", """
    select count(*) from a_hospital_order o
    left join a_doctor_scheduling s on s.id = o.order_id
    where s.id is null
""", note="BUG-022：删除医生/号源未处理关联订单会持续累积")

check("DC-06", "订单状态取值非法（status 不在 0/1）", """
    select count(*) from a_hospital_order where status not in (0,1)
""", note="BUG-026：无枚举约束")

check("DC-07", "付款标记取值非法（money_flag 不在 0/1）", """
    select count(*) from a_hospital_order where money_flag not in (0,1)
""", note="BUG-026")

# ---------- C. 号源表唯一性与合法性 ----------
check("DC-08", "同医生+日期+时段存在重复排号", """
    select count(*) from (
      select doctor_id, date, step, number from a_doctor_scheduling
      group by doctor_id, date, step, number having count(*) > 1
    ) t
""", note="BUG-023：放号未去重，表无唯一索引")

check("DC-09", "号源日期格式非法", """
    select count(*) from a_doctor_scheduling where date not like '____-__-__'
""", note="BUG-018 同型问题")

check("DC-10", "号源 order_flag 取值非法", """
    select count(*) from a_doctor_scheduling where order_flag not in (0,1)
""")

# ---------- D. 用户/角色完整性 ----------
check("DC-11", "用户角色指向不存在的用户", """
    select count(*) from a_user_role ur
    left join a_user u on u.id = ur.user_id where u.id is null
""")

check("DC-12", "ROLE_ADMIN 用户数（应为极少数，异常增大说明越权赋权）", """
    select count(*) from a_user_role ur join a_role r on r.id = ur.role_id
    where r.name = 'ROLE_ADMIN'
""", expect_zero=False, note="人工确认：当前为 1~2 个属正常")

check("DC-13", "已删除用户仍持有角色", """
    select count(*) from a_user_role ur join a_user u on u.id = ur.user_id
    where u.del_flag <> 0
""")

# ---------- E. 长度/结构类（BUG-027） ----------
check("DC-14", "留言内容超出字段长度（varchar(255)）", """
    select count(*) from a_message_board where char_length(content) > 255
""", note="BUG-027：注解写 1024、库仅 255，超长时接口 200 空体")

check("DC-15", "新闻缺少标题或描述", """
    select count(*) from a_hospital_news
    where new_title is null or new_title = '' or new_describe is null or new_describe = ''
""", note="BUG-032：无必填校验")

# ---------- F. 视图类统计（非判定，作为口径基线） ----------
STATS = {}
for k, sql in {
    "医生总数": "select count(*) from a_doctor where del_flag=0",
    "号源总数": "select count(*) from a_doctor_scheduling",
    "订单总数": "select count(*) from a_hospital_order",
    "在途订单(status=0)": "select count(*) from a_hospital_order where status=0",
    "已取消订单(status=1)": "select count(*) from a_hospital_order where status=1",
    "已付款订单(money_flag=1)": "select count(*) from a_hospital_order where money_flag=1",
    "留言总数": "select count(*) from a_message_board",
    "新闻总数": "select count(*) from a_hospital_news",
    "文件记录数": "select count(*) from a_file",
    "用户总数": "select count(*) from a_user where del_flag=0",
}.items():
    try:
        STATS[k] = one(sql)
    except Exception as e:
        STATS[k] = "ERR:" + str(e)[:60]

print("=" * 78)
print("数据库一致性核对")
print("=" * 78)
for c in CHECKS:
    flag = "OK  " if c["pass"] else "FAIL"
    print("[%s] %-6s %-42s = %s" % (flag, c["id"], c["name"], c["value"]))
print("-" * 78)
for k, v in STATS.items():
    print("  %-24s %s" % (k, v))
print("-" * 78)
bad = [c for c in CHECKS if not c["pass"]]
print("异常项：%d / %d" % (len(bad), len(CHECKS)))

json.dump({"checks": CHECKS, "stats": STATS,
           "anomalies": len(bad), "total": len(CHECKS)},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("已写入", OUT)
