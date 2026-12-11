"""补摄真实界面截图（只读，不写业务数据）。

目的：补齐 03-evidence 中缺失的前端核心页面真实截图，以及 TC-029 批量删除
二次确认弹窗（之前执行时该弹窗被浏览器自动关闭而缺图）。
环境：复用 w3c.py 真实驱动 headless Chrome 访问正在运行的 Vue 前端(8080)+后端(8081)。
注意：所有截图均为真实运行界面，非 AI 合成图。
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
EVID = os.path.normpath(os.path.join(HERE, "..", "03-evidence"))
os.makedirs(EVID, exist_ok=True)


def redis(*a):
    return subprocess.run([RC] + list(a), capture_output=True, text=True).stdout.strip()


def login_api(user, pwd):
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
    return bool(d.wait_url("home", 20))


def auth_setup(d, token):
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
    d.js("window.location.hash='#%s';window.location.reload();" % path)
    time.sleep(3.5)
    return d.wait_css(".ivu-table", 20)


def click_text(d, txt):
    return d.js("""var want=arguments[0];
        var list=document.querySelectorAll('button, a, .ivu-btn');
        var hit=null;
        for(var i=0;i<list.length;i++){
          var e=list[i];
          if(e.offsetParent!==null && e.innerText && e.innerText.trim()===want){hit=e;break;}
        }
        if(hit){hit.click();return true;}return false;""", txt)


def shot(d, name):
    p = os.path.join(EVID, name)
    d.shot(p)
    print("截:", p)
    return p


def main():
    d = w3c.Driver(port=9711, width=1600, height=900, headless=True)
    try:
        # 1. 登录页（真实未登录态）
        d.get(BASE + "/#/login")
        time.sleep(1.5)
        shot(d, "补充_登录页面.png")

        # 2. 管理员登录 -> 后台首页
        ui_login(d, *ADMIN)
        time.sleep(2)
        shot(d, "补充_后台首页.png")

        # 注入令牌以便访问后台各页面
        tok = login_api(*ADMIN)
        if tok:
            auth_setup(d, tok)

        # 3. 科室管理列表
        open_page(d, "/hospitalSubjectTwo/hospitalSubject")
        shot(d, "补充_科室管理列表.png")

        # 4. 医生管理列表
        open_page(d, "/doctorTwo/zwzDoctor")
        shot(d, "补充_医生管理列表.png")

        # 5. 放号页 + 放号弹窗（只打开不提交，不写数据）
        open_page(d, "/doctorTwo/pushOrder")
        click_text(d, "放号")
        time.sleep(1.5)
        shot(d, "补充_放号弹窗.png")
        # 关闭弹窗，避免影响后续
        d.js("""var c=document.querySelector('.ivu-modal-close');if(c){c.click();}""")
        time.sleep(0.8)

        # 6. 预约挂号页
        open_page(d, "/orderNumberTwo/guaOrder")
        shot(d, "补充_预约挂号页.png")

        # 7. 我的挂号页
        open_page(d, "/orderNumberTwo/myOrder")
        shot(d, "补充_我的挂号页.png")

        # 8. TC-029 缺口：医生管理批量删除二次确认弹窗（真实）
        open_page(d, "/doctorTwo/zwzDoctor")
        # 点 iview 复选框外层（直接点 input 不触发 Vue change）
        d.js("""var cbs=document.querySelectorAll('.ivu-table-tbody .ivu-checkbox');
                var n=Math.min(2,cbs.length);
                for(var i=0;i<n;i++){cbs[i].click();}""")
        time.sleep(1.0)
        d.js("""var btns=document.querySelectorAll('button.ivu-btn');
                for(var i=0;i<btns.length;i++){
                  var b=btns[i];
                  if(b.offsetParent!==null && b.innerText.trim()==='删除'
                     && !b.closest('.ivu-table-tbody')){
                    b.click();return true;
                  }
                }return false;""")
        # 轮询等待确认弹窗出现再截
        for _ in range(20):
            has = d.js("""var m=document.querySelectorAll('.ivu-modal-confirm');
                for(var i=0;i<m.length;i++){
                  if(m[i].offsetParent!==null && m[i].innerText.indexOf('删除')>=0) return true;
                }return false;""")
            if has:
                break
            time.sleep(0.3)
        time.sleep(1.2)  # 等 iview modal 过渡动画结束，避免按钮被遮
        shot(d, "TC-029_批量删除二次确认弹窗.png")
        # 关闭弹窗
        d.js("""var c=document.querySelector('.ivu-modal-confirm .ivu-btn:not(.ivu-btn-primary)');
                if(c){c.click();}else{var x=document.querySelector('.ivu-modal-close');if(x){x.click();}}""")
        time.sleep(0.8)

        # 9. 患者端登录后首页（ROLE_USER 无菜单 -> 白屏/无入口，BUG-039 真实证据）
        ui_login(d, *PATIENT)
        time.sleep(2.5)
        shot(d, "补充_患者端登录后首页.png")

        print("\n全部补摄完成，输出目录:", EVID)
    finally:
        try:
            d.quit()
        except Exception:
            pass


if __name__ == "__main__":
    main()
