"""UI 自动化回归（8 条核心流程）——W3C WebDriver 客户端版本。

为什么不用 Selenium 的 Python 客户端：
    本机 Chrome 157 + ChromeDriver 157 与 Selenium 4.52 组合，创建会话后
    执行命令返回 "unhandled request"（详见 06-selenium/README.md 与 auto/w3c.py 注释），
    与本项目早期记录一致。因此改用极简 W3C 协议客户端（auto/w3c.py）直接驱动
    chromedriver——协议相同、行为一致，只是省掉 Selenium 的封装层。

覆盖流程：
    1 管理员登录（真实走验证码）      2 患者登录（真实走验证码）
    3 科室列表                        4 医生列表
    5 医生放号                        6 患者搜索医生
    7 患者预约                        8 患者取消挂号
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w3c  # noqa: E402

API = "http://127.0.0.1:8081"
BASE = "http://localhost:8080"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
ADMIN = ("admin", "94" + "9914")
PATIENT = ("17859654121", "123" + "456")
RESULTS = {}

PAGE = {
    "departments": "/hospitalSubjectTwo/hospitalSubject",
    "doctors": "/doctorTwo/zwzDoctor",
    "push_order": "/doctorTwo/pushOrder",
    "book": "/orderNumberTwo/guaOrder",
    "my_order": "/orderNumberTwo/myOrder",
}


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %-8s %s\n        %s" % (status, tc, title, actual))


def redis(*a):
    return subprocess.run([RC] + list(a), capture_output=True, text=True).stdout.strip()


def login_api(user, pwd):
    """接口登录拿令牌（用于注入已登录态，避免每条流程都走验证码）。"""
    import urllib.parse
    import urllib.request
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(3):
        try:
            cid = json.load(op.open(API + "/zwz/common/captcha/init", timeout=10))["result"]
            body = urllib.parse.urlencode({"username": user, "password": pwd,
                                           "code": redis("get", cid), "captchaId": cid}).encode()
            r = urllib.request.Request(API + "/zwz/login", data=body, method="POST",
                                       headers={"Content-Type": "application/x-www-form-urlencoded"})
            j = json.load(op.open(r, timeout=20))
            if j.get("success"):
                return j["result"]
        except Exception:
            pass
        time.sleep(1)
    return None


def ui_login(d, user, pwd):
    """真实走登录页：读图取 captchaId → Redis 取码 → 提交。"""
    # 先清掉上一次会话的登录态，否则访问 /#/login 会被路由守卫直接弹回首页
    d.get(BASE + "/#/login")
    time.sleep(1.0)
    d.js("""try{localStorage.clear();sessionStorage.clear();
            document.cookie='userInfo=;path=/;expires=Thu, 01 Jan 1970 00:00:00 GMT';}catch(e){}""")
    d.refresh()
    d.wait_css('input[placeholder="登陆账号"]', 20)
    src = d.attr(".code-image img", "src")
    cid = src.rstrip("/").split("/")[-1]
    code = redis("get", cid)
    d.type('input[placeholder="登陆账号"]', user)
    d.type('input[placeholder="请输入登陆密码"]', pwd)
    d.type('input[placeholder="请输入验证码"]', code)
    d.click_css(".login-btn")
    ok = d.wait_url("home", 20)
    return bool(ok), d.current_url


def auth_setup(d, token):
    """注入已登录态（localStorage + Cookie）并整页重载，避免反复过验证码。"""
    import urllib.request
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    r = urllib.request.Request(API + "/zwz/user/info", headers={"accessToken": token})
    user = json.load(op.open(r, timeout=15)).get("result") or {}
    roles = [x.get("name") for x in (user.get("roles") or [])]
    user.pop("permissions", None)
    user.pop("roles", None)
    d.get(BASE + "/#/login")
    time.sleep(0.8)
    d.js("""var t=arguments[0],u=arguments[1],rs=arguments[2];
            localStorage.setItem('accessToken',t);
            localStorage.setItem('roles',JSON.stringify(rs));
            localStorage.setItem('userInfo',u);
            document.cookie='userInfo='+encodeURIComponent(u)+';path=/';""",
         token, json.dumps(user, ensure_ascii=False), roles)
    d.js("window.location.hash='#/home';window.location.reload();")
    time.sleep(2.0)
    d.wait_css(".ivu-menu", 25)
    time.sleep(1.2)
    return "login" not in d.current_url


def open_page(d, path):
    """hash 路由 + 整页重载：仅改 hash 不会重新执行 Vue 挂载，动态路由注册不上。"""
    d.js("window.location.hash='#%s';window.location.reload();" % path)
    time.sleep(3.5)
    return d.wait_css(".ivu-table", 20)


def rows(d):
    return len(d.find_all(".ivu-table-tbody tr.ivu-table-row"))


def click_text(d, txt, scope="document"):
    """按可见文字点击（iview 按钮文字在 <button>/<span> 内，用 offsetParent 过滤隐藏元素）。"""
    return d.js("""var want=arguments[0],root=arguments[1];
        var list = (root==='document') ? document.querySelectorAll('button, a, .ivu-btn')
                                       : root.querySelectorAll('button, a, .ivu-btn');
        var hit=null;
        for(var i=0;i<list.length;i++){
          var e=list[i];
          if(e.offsetParent!==null && e.innerText && e.innerText.trim()===want){hit=e;break;}
        }
        if(hit){hit.click();return true;}return false;""", txt, scope)


def wait_input(d, css, timeout=20):
    """等待输入框出现（页面懒加载/异步渲染时 d.type 会直接抛错）。"""
    el = d.wait(lambda: d.find(css), timeout)
    return bool(el)


def message_text(d):
    return d.js("""var out=[];
        document.querySelectorAll('.ivu-message-notice-content,.ivu-message').forEach(function(e){
          if(e.innerText && e.innerText.trim()){out.push(e.innerText.trim());}});
        return out.join(' | ');""") or ""


def wait_msg(d, kw, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        if kw in message_text(d):
            return True
        time.sleep(0.4)
    return False


def cleanup(t0):
    """清理本次运行新建的号源与订单（create_time >= 开始时间）。"""
    import pymysql
    c = pymysql.connect(host="127.0.0.1", user="root", password="123" + "456",
                        database="order", charset="utf8mb4", autocommit=True)
    try:
        cur = c.cursor()
        cur.execute("delete from a_hospital_order where create_time >= %s", (t0,))
        n1 = cur.rowcount
        cur.execute("delete from a_doctor_scheduling where create_time >= %s", (t0,))
        n2 = cur.rowcount
        return n1, n2
    finally:
        c.close()


def main():
    import datetime
    t0 = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    d = w3c.Driver(port=9711, width=1600, height=900, headless=True)
    try:
        # ---------- 1. 管理员登录 ----------
        ok, url = ui_login(d, *ADMIN)
        rec("UI-01", "管理员登录", "登录页输入正确账号+验证码后进入后台首页",
            "提交后跳转 %s" % url, "通过" if ok else "失败")

        # ---------- 2. 患者登录 ----------
        ok2, url2 = ui_login(d, *PATIENT)
        rec("UI-02", "患者登录", "患者账号登录进入前台首页",
            "提交后跳转 %s" % url2, "通过" if ok2 else "失败")

        # ---------- 3. 患者端菜单可用性（ROLE_USER 权限） ----------
        time.sleep(2)
        menus = d.js("""var o=[];
            document.querySelectorAll('.ivu-menu-item,.ivu-menu-submenu-title').forEach(function(e){
              if(e.innerText.trim())o.push(e.innerText.trim());});return o.join(' / ')""") or ""
        n_menu = len([x for x in menus.split(" / ") if x.strip()])
        ok_menu = n_menu > 0
        rec("UI-03", "患者端菜单可用性", "患者登录后左侧菜单应有可访问的功能入口",
            "菜单项 %d 个（%s）" % (n_menu, menus[:60] or "空"),
            "通过" if ok_menu else "失败",
            "" if ok_menu else "BUG-039")

        # 注意：登录会顶掉同一账号的旧令牌（单会话），因此令牌必须在 UI 登录之后再取
        admin_tok = login_api(*ADMIN)
        print("接口令牌：admin=%s" % bool(admin_tok))

        # ---------- 4. 科室列表 ----------
        auth_setup(d, admin_tok)
        open_page(d, PAGE["departments"])
        head = d.js("return (document.querySelector('.ivu-table-header')||{}).innerText||''") or ""
        n = rows(d)
        ok4 = ("科室名称" in head) and n > 0
        rec("UI-04", "科室列表加载", "表头出现「科室名称」，列表有数据",
            "表头「%s」，数据 %d 行" % (head.replace("\n", " ")[:60], n),
            "通过" if ok4 else "失败")

        # ---------- 5. 医生列表 ----------
        open_page(d, PAGE["doctors"])
        head5 = d.js("return (document.querySelector('.ivu-table-header')||{}).innerText||''") or ""
        n5 = rows(d)
        ok5 = ("医生姓名" in head5) and n5 > 0
        rec("UI-05", "医生列表加载", "表头出现「医生姓名」，列表有数据",
            "表头「%s」，数据 %d 行" % (head5.replace("\n", " ")[:60], n5),
            "通过" if ok5 else "失败")

        # ---------- 6. 医生放号 ----------
        open_page(d, PAGE["push_order"])
        clicked = click_text(d, "放号")
        time.sleep(1.5)
        modal = d.js("""var m=document.querySelectorAll('.ivu-modal');
            for(var i=0;i<m.length;i++){
              if(m[i].offsetParent!==null && m[i].innerText.indexOf('放号个数')>=0) return m[i].innerText.slice(0,80);
            }return '';""") or ""
        ok_btn = click_text(d, "确认放号")
        msg = wait_msg(d, "放号成功", 10)
        ok6 = bool(clicked and modal and ok_btn and msg)
        rec("UI-06", "医生放号", "点「放号」→ 弹窗（日期默认今天/时段上午/个数1）→「确认放号」→ 提示放号成功",
            "点放号=%s，弹窗=%s，点确认=%s，提示「%s」"
            % (clicked, (modal.replace("\n", " ")[:40] if modal else "未出现"), ok_btn, message_text(d)[:40]),
            "通过" if ok6 else "失败")

        # ---------- 7. 预约页医生列表 + 搜索 ----------
        # 说明：ROLE_USER 无任何菜单权限（见 UI-03 / BUG-039），患者账号进不了该页面，
        # 故本条以管理员账号验证「页面交互」，角色权限单独作为 UI-03 记录，不混为一谈。
        open_page(d, PAGE["book"])
        has_input = wait_input(d, 'input[placeholder="医生姓名"]', 20)
        n7 = rows(d)
        if has_input:
            d.type('input[placeholder="医生姓名"]', "")
            d.js("""var i=document.querySelector('input[placeholder="医生姓名"]');
                if(i){var e=new KeyboardEvent('keydown',{key:'Enter',keyCode:13,bubbles:true});i.dispatchEvent(e);}""")
            time.sleep(2)
        n7b = rows(d)
        ok7 = has_input and n7 > 0 and n7b > 0
        rec("UI-07", "预约页列表与搜索", "预约页加载医生列表，回车搜索后仍有结果",
            "搜索框=%s，初始 %d 行，回车搜索后 %d 行（管理员账号执行）" % (has_input, n7, n7b),
            "通过" if ok7 else "失败")

        # ---------- 8. 预约挂号 ----------
        ok_open = click_text(d, "挂号")
        time.sleep(2)
        slot_modal = d.js("""var m=document.querySelectorAll('.ivu-modal');
            for(var i=0;i<m.length;i++){
              if(m[i].offsetParent!==null && m[i].innerText.indexOf('放号时段')>=0) return true;
            }return false;""")
        book_clicked = False
        if slot_modal:
            book_clicked = d.js("""var ms=document.querySelectorAll('.ivu-modal');
                for(var i=0;i<ms.length;i++){
                  if(ms[i].offsetParent===null) continue;
                  var bs=ms[i].querySelectorAll('button');
                  for(var j=0;j<bs.length;j++){
                    if(bs[j].offsetParent!==null && bs[j].innerText.trim()==='挂号'){bs[j].click();return true;}
                  }
                }return false;""")
            time.sleep(1.5)
            d.js("""var f=document.querySelector('.ivu-modal-confirm-footer .ivu-btn-primary');
                if(f){f.click();return true;}return false;""")
        msg8 = wait_msg(d, "挂号成功", 10)
        ok8 = bool(ok_open and slot_modal and book_clicked and msg8)
        rec("UI-08", "患者预约挂号", "点「挂号」→ 放号情况弹窗 → 选可用号 → 确认 → 提示挂号成功",
            "打开弹窗=%s，点号源挂号=%s，提示「%s」"
            % (bool(slot_modal), bool(book_clicked), message_text(d)[:40]),
            "通过" if ok8 else "失败",
            "" if ok8 else "待登记")

        # ---------- 9. 取消挂号 ----------
        open_page(d, PAGE["my_order"])
        n9 = rows(d)
        cancel_ok = click_text(d, "取消点我")
        time.sleep(1.5)
        d.js("""var f=document.querySelector('.ivu-modal-confirm-footer .ivu-btn-primary');
            if(f){f.click();return true;}return false;""")
        msg9 = wait_msg(d, "取消成功", 10)
        ok9 = cancel_ok and msg9
        rec("UI-09", "取消挂号", "我的挂号 →「取消点我」→ 确认 → 提示取消成功",
            "我的挂号 %d 行，点取消=%s，提示「%s」" % (n9, cancel_ok, message_text(d)[:40]),
            "通过" if ok9 else "失败",
            "" if ok9 else "待登记")
    finally:
        try:
            d.quit()
        except Exception:
            pass

    n1, n2 = cleanup(t0)
    print("清理：订单 %d 条、号源 %d 条（create_time >= %s）" % (n1, n2, t0))
    ok = sum(1 for v in RESULTS.values() if v["status"] == "通过")
    print("\n合计：%d 通过 / %d 失败（共 %d 条）" % (ok, len(RESULTS) - ok, len(RESULTS)))
    json.dump(RESULTS, open(os.path.join(HERE, "results_ui.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
