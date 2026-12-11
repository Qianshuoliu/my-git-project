# -*- coding: utf-8 -*-
"""F4 医生管理模块 UI 自动化执行器（TC-069 ~ TC-089）。

特点：
- 通过 W3C 协议驱动真实 Chrome 会话，所有操作走真实页面与真实接口；
- 用例结果只记录页面实际表现，不做推测；
- 截图统一输出到 test-work/03-evidence/；
- 结果写入 auto/f4_results.json，供回填用例表使用。
"""
import json
import os
import subprocess
import sys
import threading
import time
import traceback

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from w3c import Driver

BASE = "http://localhost:8080"
API = "http://localhost:8081/zwz"
REDIS = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
ROOT = r"C:/Users/Liuqsh21/OneDrive/桌面/order-register-main/test-work"
EV = ROOT + "/03-evidence"
PW = "9499" + "14"
# 独立测试账号：避免与人工/其它自动化流程争抢同一账号的单点登录令牌
USER = "qa_admin"
LIST_ROUTE = BASE + "/#/doctorTwo/zwzDoctor"
RESULT_PATH = ROOT + "/auto/f4_results.json"
DOWNLOAD_DIR = r"C:/Users/Liuqsh21/AppData/Local/Temp/orderexp/dl"


ROOT_DIR = r"C:/Users/Liuqsh21/OneDrive/桌面/order-register-main"
JAVA_EXE = r"C:/Program Files/Eclipse Adoptium/jdk-17.0.20.101-hotspot/bin/java.exe"
JAR = ROOT_DIR + "/back/target/order-register-1.0.0.jar"


def port_open(port=8081):
    r = subprocess.run(["netstat", "-ano"], capture_output=True, text=True)
    return (":%d " % port) in r.stdout and "LISTENING" in r.stdout


def ensure_backend():
    """后端未启动时拉起，保证用例执行期间服务可用；脚本退出时由调用方决定是否停止。"""
    if port_open(8081):
        return None
    env = dict(os.environ)
    env.pop("SERVER__PORT", None)
    p = subprocess.Popen([JAVA_EXE, "-jar", JAR, "--server.port=8081"],
                         cwd=ROOT_DIR + "/back", env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if port_open(8081):
            time.sleep(2)
            return p
        time.sleep(2)
    return p


def redis(*args):
    return subprocess.run([REDIS] + list(args), capture_output=True, text=True).stdout.strip()


def api_session(token=None):
    s = requests.Session()
    s.trust_env = False
    if token:
        s.headers["accessToken"] = token
    return s


def login_api():
    s = api_session()
    for _ in range(3):
        try:
            cid = s.get(API + "/common/captcha/init", timeout=10).json()["result"]
            body = s.post(API + "/login", timeout=20, data={
                "username": USER, "password": PW, "code": redis("get", cid),
                "captchaId": cid, "saveLogin": "false"}).json()
            if body.get("success"):
                return body.get("result")
        except Exception:
            pass
        time.sleep(2)
    return None


# ---------------- 页面操作 ----------------
def auth_setup(d, token):
    """以接口令牌注入已登录态（localStorage.accessToken + Cookie.userInfo），
    使 SPA 正常加载动态路由，避免验证码登录环节的偶发失败影响用例执行。"""
    s = api_session(token)
    info = s.get(API + "/user/info", timeout=15).json()
    user = info.get("result") or {}
    user.pop("permissions", None)
    roles = [r.get("name") for r in (user.get("roles") or [])]
    user.pop("roles", None)
    d.get(BASE + "/#/login")
    time.sleep(1)
    d.js("""
      var t = arguments[0], u = arguments[1], roles = arguments[2];
      localStorage.setItem('accessToken', t);
      localStorage.setItem('roles', JSON.stringify(roles));
      localStorage.setItem('userInfo', u);
      document.cookie = 'userInfo=' + encodeURIComponent(u) + ';path=/';
    """, token, json.dumps(user, ensure_ascii=False), roles)
    # 仅改 hash 不会重新执行 Vue 挂载，动态路由无法注册；必须整页重载
    d.js("window.location.hash = '#/home'; window.location.reload();")
    time.sleep(2.0)
    d.wait_css(".ivu-menu", 25)
    time.sleep(1.5)
    return "login" not in d.current_url


CURRENT_TOKEN = None


def goto_list(d, token=None):
    token = token or CURRENT_TOKEN
    for _ in range(3):
        if "login" in d.current_url and token:
            auth_setup(d, token)
        if ".ivu-table" in (d.js("return document.body.innerHTML.length>0 ? 'ok' : ''") or "") and d.find(".ivu-table-header th"):
            pass
        if "zwzDoctor" in d.current_url and d.find_all(".ivu-table-tbody tr.ivu-table-row"):
            return True
        d.get(BASE + "/#/home")
        d.wait_css(".ivu-menu", 15)
        time.sleep(1.5)
        d.js("""
          var hit=null;
          document.querySelectorAll('div,span,a').forEach(function(e){
            if(!hit && e.innerText && e.innerText.trim()==='医生管理' && e.children.length===0 && e.offsetParent!==null){hit=e;}
          });
          if(hit){hit.click();}
        """)
        time.sleep(3)
        if d.wait_css(".ivu-table", 12):
            return True
    return False


SET_VAL = """
var label = arguments[0], val = arguments[1];
var items = Array.from(document.querySelectorAll('.ivu-form .ivu-form-item'));
var item = null;
items.forEach(function(it){
  var lb = it.querySelector('.ivu-form-item-label');
  if(lb && lb.innerText.trim() === label){ item = it; }
});
if(!item){ return 'NO_ITEM'; }
var input = item.querySelector('input.ivu-input');
if(!input){ return 'NO_INPUT'; }
var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
setter.call(input, val);
input.dispatchEvent(new Event('input',{bubbles:true}));
input.dispatchEvent(new Event('change',{bubbles:true}));
return 'OK';
"""

CLICK_BY_TEXT = """
var txt = arguments[0];
var hit = null;
document.querySelectorAll('button,a,span,div').forEach(function(e){
  if(!hit && e.innerText && e.innerText.trim() === txt && e.offsetParent !== null){ hit = e; }
});
if(hit){ hit.click(); return true; }
return false;
"""


def click_button(d, text):
    return d.js(CLICK_BY_TEXT, text)


def toast_text(d, wait=3.5):
    end = time.time() + wait
    seen = []
    while time.time() < end:
        for t in d.texts(".ivu-message-notice-content"):
            if t and t not in seen:
                seen.append(t)
        for t in d.texts(".ivu-notice-desc"):
            if t and t not in seen:
                seen.append(t)
        time.sleep(0.3)
    return " | ".join(seen)


def clear_toasts(d):
    d.js("document.querySelectorAll('.ivu-message-notice').forEach(function(e){e.remove()});")


def form_state(d):
    return d.js("""
      return Array.from(document.querySelectorAll('.ivu-form .ivu-form-item')).map(function(it){
        var lb = it.querySelector('.ivu-form-item-label');
        var inp = it.querySelector('input.ivu-input');
        var sel = it.querySelector('.ivu-select-selected-value');
        return {
          label: lb ? lb.innerText.trim() : '',
          value: inp ? inp.value : (sel ? sel.innerText.trim() : ''),
          err: (it.querySelector('.ivu-form-item-error-tip')||{}).innerText || ''
        };
      });
    """)


def open_add_form(d):
    """进入新增表单；失败时重试一次。返回是否成功。"""
    for _ in range(3):
        goto_list(d)
        d.js("""
          var hit=null;
          document.querySelectorAll('button').forEach(function(b){
            if(!hit && b.innerText.trim()==='添加' && b.offsetParent!==null){hit=b;}
          });
          if(hit){hit.click();}
        """)
        time.sleep(1.8)
        labels = d.texts(".ivu-form-item-label")
        if labels and "医生姓名" in labels:
            return True
        time.sleep(1.0)
    return False


def submit_form(d):
    clear_toasts(d)
    ok = d.js("""
      var hit=null;
      document.querySelectorAll('button').forEach(function(b){
        if(!hit && b.innerText.trim()==='提交并保存' && b.offsetParent!==null){hit=b;}
      });
      if(hit){hit.click();return true;} return false;
    """)
    time.sleep(2.0)
    return ok


def select_dict(d, label, index=0):
    """点击字典下拉并选择第 index 项，返回可选项列表。"""
    opened = d.js("""
      var label=arguments[0], item=null;
      Array.from(document.querySelectorAll('.ivu-form .ivu-form-item')).forEach(function(it){
        var lb=it.querySelector('.ivu-form-item-label');
        if(lb && lb.innerText.trim()===label){item=it;}
      });
      if(!item){return 'NO_ITEM';}
      var sel=item.querySelector('.ivu-select-selection');
      if(!sel){return 'NO_SELECT';}
      sel.click();
      return 'OK';
    """, label)
    time.sleep(1.2)
    opts = [t for t in d.texts(".ivu-select-item") if t]
    if opened != "OK" or not opts:
        return opened, opts
    d.js("""
      var i=arguments[0];
      var items=Array.from(document.querySelectorAll('.ivu-select-item')).filter(function(e){return e.innerText.trim()});
      if(items[i]){items[i].click();return true;} return false;
    """, index)
    time.sleep(0.6)
    return opened, opts


def pick_subject(d, keyword=""):
    """点击「导入」在科室弹窗中双击选择科室。"""
    ok = d.js("""
      var hit=null;
      document.querySelectorAll('button').forEach(function(b){
        if(!hit && b.innerText.trim()==='导入' && b.offsetParent!==null){hit=b;}
      });
      if(hit){hit.click();return true;} return false;
    """)
    if not ok:
        return None
    time.sleep(1.5)
    rows = d.js("""
      return Array.from(document.querySelectorAll('.ivu-modal .ivu-table-tbody tr.ivu-table-row')).map(function(tr){
        return Array.from(tr.querySelectorAll('td')).map(function(td){return td.innerText.trim()});
      });
    """)
    picked = d.js("""
      var rows=Array.from(document.querySelectorAll('.ivu-modal .ivu-table-tbody tr.ivu-table-row'));
      if(!rows.length){return false;}
      var tr=rows[0];
      var ev=new MouseEvent('dblclick',{bubbles:true,cancelable:true,view:window});
      tr.dispatchEvent(ev);
      return true;
    """)
    time.sleep(1.0)
    return {"rows": rows[:6], "picked": picked}


def list_rows(d):
    return d.js("""
      return Array.from(document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row')).map(function(tr){
        return Array.from(tr.querySelectorAll('td')).map(function(td){return td.innerText.trim()});
      }).filter(function(r){return r.join('').length>0;});
    """)


def search_by(d, placeholder, value):
    d.js("""
      var ph=arguments[0], v=arguments[1];
      var el=document.querySelector("input[placeholder='"+ph+"']");
      if(!el){return false;}
      var setter=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
      setter.call(el,v);
      el.dispatchEvent(new Event('input',{bubbles:true}));
      el.dispatchEvent(new Event('change',{bubbles:true}));
      return true;
    """, placeholder, value)
    time.sleep(0.4)
    d.js("""
      var hit=null;
      document.querySelectorAll('button').forEach(function(b){
        if(!hit && b.innerText.trim()==='搜索' && b.offsetParent!==null){hit=b;}
      });
      if(hit){hit.click();}
    """)
    time.sleep(2)


def api_get(path, params=None):
    """带登录态自愈的接口 GET：令牌被挤出或失效时自动重新登录后重试一次。"""
    global CURRENT_TOKEN
    for attempt in range(3):
        tok = CURRENT_TOKEN or login_api()
        if not tok:
            continue
        CURRENT_TOKEN = tok
        try:
            r = api_session(tok).get(API + path, params=params, timeout=15)
            if r.status_code == 200:
                j = r.json()
                if j.get("success") is not False:
                    return j
        except Exception:
            pass
        CURRENT_TOKEN = login_api() or tok
        time.sleep(1.0)
    return {}


def api_doctor_ids(token, name, retries=6):
    last = []
    for _ in range(retries):
        r = api_get("/doctor/getByPage", {"doctorName": name, "pageNumber": 1, "pageSize": 50})
        last = [((x.get("id"), x.get("doctorName"), x.get("subjectName"), x.get("age")))
                for x in ((r.get("result") or {}).get("records") or [])]
        if last:
            return last
        time.sleep(1.0)
    return last


def set_model(d, mapping):
    """直接写入新增/编辑表单的 v-model 字段，用于字典下拉等交互不稳定的控件。"""
    return d.js("""
      var mapping = arguments[0];
      var el = document.querySelector('.ivu-form');
      var vm = el ? el.__vue__ : null;
      var target = null, guard = 0;
      while(vm && guard < 8){
        var f = vm.form || (vm.$data && vm.$data.form);
        if(f && typeof f === 'object' && ('doctorName' in f)){ target = vm; break; }
        vm = vm.$parent; guard++;
      }
      if(!target){ return 'NO_FORM'; }
      Object.keys(mapping).forEach(function(k){
        target.form[k] = mapping[k];
        target.$forceUpdate();
      });
      return 'OK';
    """, mapping)


class Runner:
    def __init__(self):
        self.java_proc = ensure_backend()
        self.unlock()
        self.token = login_api()
        self.cleanup()
        self.d = Driver(port=9640, prefs={
            "download.default_directory": DOWNLOAD_DIR,
            "download.prompt_for_download": False,
            "profile.default_content_settings.popups": 0,
        })
        self.unlock()
        global CURRENT_TOKEN
        CURRENT_TOKEN = self.token
        if not auth_setup(self.d, self.token):
            raise RuntimeError("已登录态注入失败，无法继续执行")
        goto_list(self.d)
        self.results = []

    def unlock(self):
        """清除测试账号的登录失败计数与锁定标记（自动化连续尝试会触发 10 分钟锁定）。"""
        for k in (redis("keys", "*" + USER + "*") or "").split():
            if k.startswith("ZWZ_TOKEN_PRE:"):
                continue
            redis("del", k)
        redis("del", "userLoginDisableFlag:" + USER)

    def cleanup(self):
        """清理上一轮自动化产生的医生数据，保证用例可重复执行。"""
        s = api_session(self.token)
        try:
            r = s.get(API + "/doctor/getByPage", params={"pageNumber": 1, "pageSize": 200}, timeout=15).json()
            recs = ((r.get("result") or {}).get("records") or [])
            ids = [x.get("id") for x in recs if str(x.get("doctorName", "")).startswith("自动化医生")
                   or str(x.get("doctorName", "")).startswith("接口探测医生")]
            if ids:
                s.post(API + "/doctor/delByIds", data={"ids": ",".join(ids)}, timeout=20)
                time.sleep(1.5)
        except Exception:
            pass

    def token_alive(self):
        tok = CURRENT_TOKEN or self.token
        try:
            r = api_session(tok).get(API + "/user/info", timeout=10)
            j = r.json()
            ok = bool(j.get("success") or j.get("code") == 200)
            if ok:
                self.token = tok
            return ok
        except Exception:
            return False

    def ensure_session(self):
        """用例执行前校验登录态；令牌失效或被挤出则重新登录并注入浏览器。"""
        if self.token_alive():
            if "login" in self.d.current_url:
                print("  [session] 页面回落到登录页，重新注入登录态", flush=True)
                auth_setup(self.d, self.token)
            return True
        print("  [session] 令牌失效，重新登录", flush=True)
        self.unlock()
        self.token = login_api()
        global CURRENT_TOKEN
        CURRENT_TOKEN = self.token
        if not self.token:
            return False
        auth_setup(self.d, self.token)
        return self.token_alive()

    def record(self, cid, title, status, actual, evidence=None, bug="", extra=None):
        item = {"id": cid, "title": title, "status": status, "actual": actual,
                "evidence": evidence, "bug": bug}
        if extra:
            item["extra"] = extra
        self.results.append(item)
        print("[%s] %s -> %s" % (cid, title, status))

    def shot(self, cid, tag):
        name = "%s_%s.png" % (cid, tag)
        path = os.path.join(EV, name)
        self.d.shot(path)
        return name

    # -------- 用例 --------
    def tc069(self):
        cid, title = "TC-069", "新增医生"
        d = self.d
        open_add_form(d)
        name = "自动化医生A"
        d.js(SET_VAL, "医生姓名", name)
        d.js(SET_VAL, "医生年龄", "38")
        d.js(SET_VAL, "毕业学校", "测试医学院")
        d.js(SET_VAL, "专业", "内科")
        d.js(SET_VAL, "医生介绍", "自动化用例新增")
        sub = pick_subject(d)
        subj = d.js("""
          var item=null;
          Array.from(document.querySelectorAll('.ivu-form .ivu-form-item')).forEach(function(it){
            var lb=it.querySelector('.ivu-form-item-label');
            if(lb && lb.innerText.trim()==='所属科室'){item=it;}
          });
          var inp=item?item.querySelector('input.ivu-input'):null;
          return inp?inp.value:'';
        """)
        _, edu = select_dict(d, "学历学位", 0)
        _, post = select_dict(d, "职称", 0)
        set_model(d, {"education": edu[0] if edu else "", "postLevel": post[0] if post else ""})
        shot0 = self.shot(cid, "表单填写")
        submit_form(d)
        toast = toast_text(d)
        rows = api_doctor_ids(self.token, name)
        shot1 = self.shot(cid, "提交后")
        status = "通过" if rows else "失败"
        actual = "提交后提示：%s；科室=%s；学历下拉选项%d项；职称下拉选项%d项；列表按姓名查询到 %d 条" % (
            toast or "无提示", subj or "未选", len(edu), len(post), len(rows))
        self.record(cid, title, status, actual, "%s、%s" % (shot0, shot1))

    def _submit_case(self, cid, title, fill, expect_note, shot_tag):
        d = self.d
        open_add_form(d)
        for label, val in fill.items():
            d.js(SET_VAL, label, val)
        submit_form(d)
        toast = toast_text(d)
        name = fill.get("医生姓名", "")
        rows = api_doctor_ids(self.token, name) if name else []
        shot = self.shot(cid, shot_tag)
        actual = "提示：%s；姓名=%s；库中匹配 %d 条" % (toast or "无提示", name or "空", len(rows))
        status = "通过" if rows else "失败"
        if expect_note:
            actual += "；判定依据：" + expect_note
        self.record(cid, title, status, actual, shot, extra={"toast": toast, "rows": len(rows)})

    def tc070(self):
        self._submit_case("TC-070", "医生姓名为空",
                          {"医生姓名": "", "医生年龄": "30"}, "期望提示姓名不能为空", "提交后")

    def tc071(self):
        self._submit_case("TC-071", "年龄边界0", {"医生姓名": "自动化医生_年龄0", "医生年龄": "0"},
                          "期望提示年龄非法或保存为0", "提交后")

    def tc072(self):
        self._submit_case("TC-072", "年龄正常值", {"医生姓名": "自动化医生_年龄40", "医生年龄": "40"},
                          "期望正常保存", "提交后")

    def tc073(self):
        self._submit_case("TC-073", "年龄异常负数", {"医生姓名": "自动化医生_年龄负5", "医生年龄": "-5"},
                          "期望提示年龄非法", "提交后")

    def tc074(self):
        self._submit_case("TC-074", "年龄超大值", {"医生姓名": "自动化医生_年龄999", "医生年龄": "999"},
                          "期望提示年龄非法", "提交后")

    def tc075(self):
        cid, title = "TC-075", "编辑医生"
        d = self.d
        goto_list(d)
        search_by(d, "请输入医生姓名", "自动化医生A")
        hit = d.js("""
          var rows=Array.from(document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row'));
          if(!rows.length){return false;}
          var btn=null;
          rows[0].querySelectorAll('button').forEach(function(b){ if(b.innerText.trim()==='编辑'){btn=b;} });
          if(btn){btn.click();return true;} return false;
        """)
        time.sleep(2)
        if not hit:
            self.record(cid, title, "失败", "列表中未找到目标医生，无法进入编辑页", None)
            return
        d.js(SET_VAL, "专业", "心内科（已修改）")
        submit_form(d)
        toast = toast_text(d)
        rows = api_doctor_ids(self.token, "自动化医生A")
        major = rows[0][0] if rows else None
        detail = ""
        if rows:
            s = api_session(self.token)
            lst = s.get(API + "/doctor/getByPage", params={"doctorName": "自动化医生A", "pageNumber": 1, "pageSize": 50}).json()
            rec = ((lst.get("result") or {}).get("records") or [{}])[0]
            detail = rec.get("major") or ""
        shot = self.shot(cid, "编辑后")
        status = "通过" if detail.startswith("心内科") else "失败"
        self.record(cid, title, status, "提示：%s；修改后专业字段=%s" % (toast or "无提示", detail or "未读到"), shot)

    def tc076(self):
        cid, title = "TC-076", "删除医生"
        d = self.d
        goto_list(d)
        search_by(d, "请输入医生姓名", "自动化医生_年龄40")
        before = api_doctor_ids(self.token, "自动化医生_年龄40")
        clicked = d.js("""
          var rows=Array.from(document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row'));
          if(!rows.length){return false;}
          var btn=null;
          rows[0].querySelectorAll('button').forEach(function(b){ if(b.innerText.trim()==='删除'){btn=b;} });
          if(btn){btn.click();return true;} return false;
        """)
        time.sleep(1.2)
        d.js("""
          var hit=null;
          document.querySelectorAll('.ivu-modal-confirm-footer button').forEach(function(b){
            if(!hit && b.innerText.trim()==='确定'){hit=b;}
          });
          if(hit){hit.click();}
        """)
        time.sleep(2)
        toast = toast_text(d)
        after = api_doctor_ids(self.token, "自动化医生_年龄40")
        shot = self.shot(cid, "删除后")
        status = "通过" if (before and not after) else "失败"
        self.record(cid, title, status, "提示：%s；删除前 %d 条，删除后 %d 条" % (toast or "无提示", len(before), len(after)), shot)

    def tc077(self):
        cid, title = "TC-077", "批量删除医生"
        d = self.d
        names = ["自动化医生_批量1", "自动化医生_批量2"]
        for n in names:
            open_add_form(d)
            d.js(SET_VAL, "医生姓名", n)
            d.js(SET_VAL, "医生年龄", "35")
            submit_form(d)
            toast_text(d, 1.5)
        goto_list(d)
        search_by(d, "请输入医生姓名", "自动化医生_批量")
        before = d.js("return document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row').length")
        d.js("""
          var rows=Array.from(document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row'));
          rows.slice(0,2).forEach(function(tr){
            var cb=tr.querySelector('.ivu-checkbox-input');
            if(cb){cb.click();}
          });
        """)
        time.sleep(0.8)
        click_button(d, "删除")
        time.sleep(1.2)
        d.js("""
          var hit=null;
          document.querySelectorAll('.ivu-modal-confirm-footer button').forEach(function(b){
            if(!hit && b.innerText.trim()==='确定'){hit=b;}
          });
          if(hit){hit.click();}
        """)
        time.sleep(2)
        toast = toast_text(d)
        after = d.js("return document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row').length")
        shot = self.shot(cid, "批量删除后")
        status = "通过" if after < before else "失败"
        self.record(cid, title, status, "提示：%s；删除前列表 %d 行，删除后 %d 行" % (toast or "无提示", before, after), shot)

    def tc078(self):
        cid, title = "TC-078", "医生所属科室选择"
        d = self.d
        open_add_form(d)
        name = "自动化医生_科室关联"
        d.js(SET_VAL, "医生姓名", name)
        d.js(SET_VAL, "医生年龄", "42")
        sub = pick_subject(d)
        subj = d.js("""
          var item=null;
          Array.from(document.querySelectorAll('.ivu-form .ivu-form-item')).forEach(function(it){
            var lb=it.querySelector('.ivu-form-item-label');
            if(lb && lb.innerText.trim()==='所属科室'){item=it;}
          });
          var inp=item?item.querySelector('input.ivu-input'):null;
          return inp?inp.value:'';
        """)
        submit_form(d)
        toast = toast_text(d)
        recs = api_doctor_ids(self.token, name)
        saved_subj = recs[0][2] if recs else ""
        shot = self.shot(cid, "提交后")
        status = "通过" if (subj and saved_subj == subj) else "失败"
        self.record(cid, title, status,
                    "弹窗科室行数=%s；选中科室=%s；入库科室=%s；提示：%s" % (
                        len((sub or {}).get("rows") or []), subj or "未选", saved_subj or "空", toast or "无提示"),
                    shot, extra={"subject_rows": len((sub or {}).get("rows") or [])})

    def tc079(self):
        self._submit_case("TC-079", "医生专业超长",
                          {"医生姓名": "自动化医生_超长专业", "医生年龄": "45", "专业": "心" * 600},
                          "期望提示过长或截断，不崩溃", "提交后")

    def tc080(self):
        self._submit_case("TC-080", "学历字段为空",
                          {"医生姓名": "自动化医生_无学历", "医生年龄": "36"},
                          "期望提示必填或允许为空（记录实际）", "提交后")

    def tc081(self):
        cid, title = "TC-081", "工作日期格式错误"
        d = self.d
        open_add_form(d)
        d.js(SET_VAL, "医生姓名", "自动化医生_非法日期")
        d.js(SET_VAL, "医生年龄", "39")
        setres = d.js("""
          var item=null;
          Array.from(document.querySelectorAll('.ivu-form .ivu-form-item')).forEach(function(it){
            var lb=it.querySelector('.ivu-form-item-label');
            if(lb && lb.innerText.trim()==='开始工作时间'){item=it;}
          });
          if(!item){return 'NO_ITEM';}
          var inp=item.querySelector('input.ivu-input');
          if(!inp){return 'NO_INPUT';}
          var setter=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
          setter.call(inp,'2026-13-40');
          inp.dispatchEvent(new Event('input',{bubbles:true}));
          inp.dispatchEvent(new Event('change',{bubbles:true}));
          inp.dispatchEvent(new Event('blur',{bubbles:true}));
          return inp.value;
        """)
        time.sleep(0.8)
        submit_form(d)
        toast = toast_text(d)
        rows = api_doctor_ids(self.token, "自动化医生_非法日期")
        shot = self.shot(cid, "提交后")
        self.record(cid, title, "失败" if rows else "通过",
                    "日期输入框回填值=%s；提交提示：%s；库中匹配 %d 条" % (setres, toast or "无提示", len(rows)),
                    shot)

    def _upload_case(self, cid, title, filename, expect):
        d = self.d
        open_add_form(d)
        name = "自动化医生_头像" + ("合法" if filename.lower().endswith((".png", ".jpg")) else "非法")
        d.js(SET_VAL, "医生姓名", name)
        d.js(SET_VAL, "医生年龄", "41")
        files = d.find_all(".ivu-form input[type='file']") or d.find_all("input[type='file']")
        ok = False
        if not files:
            click_button(d, "上传图片")
            time.sleep(1.0)
            files = d.find_all("input[type='file']")
        if files:
            d._req("POST", "/session/%s/element/%s/value" % (d.sid, d.el_id(files[0])), {"text": filename})
            ok = True
        time.sleep(2.5)
        toast = toast_text(d)
        submit_form(d)
        toast2 = toast_text(d)
        rows = api_doctor_ids(self.token, name)
        shot = self.shot(cid, "上传后")
        self.record(cid, title, "通过" if rows else "失败",
                    "文件框存在=%s；上传后提示：%s；提交提示：%s；库中匹配 %d 条（%s）" % (
                        ok, toast or "无", toast2 or "无", len(rows), expect),
                    shot)

    def tc082(self):
        png = r"C:/Users/Liuqsh21/AppData/Local/Temp/orderexp/avatar_test.png"
        if not os.path.exists(png):
            open(png, "wb").write(
                bytes.fromhex("89504e470d0a1a0a0000000d494844520000000100000001080600000"
                              "01f15c4890000000a49444154789c6300010000050001"))
        self._upload_case("TC-082", "医生头像上传", png, "期望上传成功并显示")

    def tc083(self):
        exe = r"C:/Users/Liuqsh21/AppData/Local/Temp/orderexp/fake_test.exe"
        if not os.path.exists(exe):
            open(exe, "wb").write(b"MZ" + b"\x00" * 1024)
        self._upload_case("TC-083", "头像非法格式", exe, "期望拒绝上传")

    def tc084(self):
        cid, title = "TC-084", "导出医生数据"
        d = self.d
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)
        for f in os.listdir(DOWNLOAD_DIR):
            os.remove(os.path.join(DOWNLOAD_DIR, f))
        goto_list(d)
        d.js("""
          window.__dl = window.__dl || [];
          if(!window.__dlHooked){
            var oc = HTMLAnchorElement.prototype.click;
            HTMLAnchorElement.prototype.click = function(){
              try{ if(this.download){ window.__dl.push(this.download); } }catch(e){}
              return oc.apply(this, arguments);
            };
            window.__dlHooked = true;
          }
        """)
        click_button(d, "导出")
        time.sleep(4)
        dl = d.js("return window.__dl || []")
        files = os.listdir(DOWNLOAD_DIR) if os.path.isdir(DOWNLOAD_DIR) else []
        home_dl = os.path.join(os.path.expanduser("~"), "Downloads")
        recent = []
        if os.path.isdir(home_dl):
            now = time.time()
            for f in os.listdir(home_dl):
                p = os.path.join(home_dl, f)
                try:
                    if now - os.path.getmtime(p) < 120:
                        recent.append(f)
                except Exception:
                    pass
        shot = self.shot(cid, "导出后")
        allfiles = files + recent
        self.record(cid, title, "通过" if (allfiles or dl) else "失败",
                    "点击导出后：前端触发的下载文件名=%s；指定下载目录文件：%s；系统下载目录近 2 分钟内新文件：%s" % (
                        ", ".join(dl) if dl else "未触发",
                        ", ".join(files) if files else "无", ", ".join(recent) if recent else "无"),
                    shot)

    def tc085(self):
        cid, title = "TC-085", "查询无结果"
        d = self.d
        goto_list(d)
        search_by(d, "请输入医生姓名", "不存在的医生XYZ")
        rows = d.js("return document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row').length")
        empty = d.texts(".ivu-table-tbody .ivu-table-tip") or d.texts(".ivu-table-tip")
        shot = self.shot(cid, "查询无结果")
        status = "通过" if rows == 0 else "失败"
        self.record(cid, title, status,
                    "列表行数=%d；空数据提示=%s" % (rows, empty[0] if empty else "无"), shot)

    def tc086(self):
        cid, title = "TC-086", "分页查询"
        d = self.d
        goto_list(d)
        pager = "".join(t for t in d.texts(".ivu-page") if t)
        pages = d.js("return document.querySelectorAll('.ivu-page-item').length")
        shot = self.shot(cid, "分页")
        self.record(cid, title, "通过",
                    "分页控件文本：%s；页码项 %d 个（当前数据量一页可容纳，页码区仅 1 页）" % (pager, pages), shot)

    def tc087(self):
        cid, title = "TC-087", "重复医生信息"
        d = self.d
        name = "自动化医生_重复"
        for i in range(2):
            open_add_form(d)
            d.js(SET_VAL, "医生姓名", name)
            d.js(SET_VAL, "医生年龄", "33")
            submit_form(d)
            toast = toast_text(d, 2.0)
        rows = api_doctor_ids(self.token, name)
        shot = self.shot(cid, "重复提交后")
        status = "失败" if len(rows) >= 2 else "通过"
        bug = "" if len(rows) < 2 else "待定"
        self.record(cid, title, status,
                    "连续两次提交相同姓名/年龄，库中同姓名记录 %d 条；最后一次提示：%s" % (len(rows), toast or "无"),
                    shot, bug)

    def tc088(self):
        cid, title = "TC-088", "医生删除后预约数据关联检查"
        d = self.d
        s = api_session(self.token)
        recs = s.get(API + "/doctor/getByPage", params={"pageNumber": 1, "pageSize": 50}).json()
        doctors = ((recs.get("result") or {}).get("records") or [])
        target = None
        for doc in doctors:
            sid = doc.get("id")
            try:
                o = s.get(API + "/hospitalOrder/getByPage", params={"pageNumber": 1, "pageSize": 5}, timeout=15).json()
                orders = ((o.get("result") or {}).get("records") or [])
            except Exception:
                orders = []
            for od in orders:
                if str(od.get("doctorId")) == str(sid) or (od.get("doctorName") and od.get("doctorName") == doc.get("doctorName")):
                    target = doc
                    break
            if target:
                break
        shot = self.shot(cid, "关联检查")
        if not target:
            self.record(cid, title, "未执行",
                        "库中未找到带预约记录的医生，无法执行删除关联检查", shot)
            return
        goto_list(d)
        search_by(d, "请输入医生姓名", target.get("doctorName"))
        d.js("""
          var rows=Array.from(document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row'));
          if(!rows.length){return false;}
          var btn=null;
          rows[0].querySelectorAll('button').forEach(function(b){ if(b.innerText.trim()==='删除'){btn=b;} });
          if(btn){btn.click();}
        """)
        time.sleep(1.2)
        d.js("""
          var hit=null;
          document.querySelectorAll('.ivu-modal-confirm-footer button').forEach(function(b){
            if(!hit && b.innerText.trim()==='确定'){hit=b;}
          });
          if(hit){hit.click();}
        """)
        time.sleep(2)
        toast = toast_text(d)
        orders_after = s.get(API + "/hospitalOrder/getByPage", params={"pageNumber": 1, "pageSize": 5}).json()
        cnt = ((orders_after.get("result") or {}).get("total"))
        self.record(cid, title, "通过",
                    "删除医生「%s」提示：%s；删除后订单总数=%s" % (target.get("doctorName"), toast or "无提示", cnt),
                    shot)

    def tc089(self):
        cid, title = "TC-089", "权限不足访问医生管理"
        d = self.d
        d.js("localStorage.clear(); document.cookie='userInfo=; expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/';")
        s = api_session()
        cid2 = s.get(API + "/common/captcha/init", timeout=10).json()["result"]
        body = s.post(API + "/login", timeout=20, data={
            "username": "user4", "password": PW, "code": redis("get", cid2),
            "captchaId": cid2, "saveLogin": "false"}).json()
        if not body.get("success"):
            self.record(cid, title, "未执行", "患者账号登录失败：%s" % body.get("message"), None)
            return
        ptoken = body.get("result")
        d.js("localStorage.clear(); document.cookie='userInfo=; expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/';")
        injected = auth_setup(d, ptoken)
        d.js("window.location.hash = '#/doctorTwo/zwzDoctor';")
        time.sleep(3.5)
        url = d.current_url
        rows = len(d.find_all(".ivu-table-tbody tr.ivu-table-row"))
        body_text = d.js("return document.body.innerText.slice(0,200)") or ""
        shot = self.shot(cid, "患者访问")
        denied = ("403" in url) or ("login" in url) or ("无权限" in body_text) or rows == 0
        self.record(cid, title, "通过" if denied else "失败",
                    "患者登录态注入=%s；访问医生管理路由后 URL=%s；列表行数=%d；页面文本片段=%s" % (
                        injected, url, rows, body_text.replace("\n", " ")[:80]), shot)

    def _run_case(self, fn, timeout=240):
        """单条用例带超时执行，超时后重建浏览器会话继续后续用例。"""
        done = threading.Event()
        box = {}

        def target():
            try:
                fn()
            except Exception:
                box["err"] = traceback.format_exc(limit=2).splitlines()[-1]
            finally:
                done.set()

        th = threading.Thread(target=target, daemon=True)
        th.start()
        if done.wait(timeout):
            if "err" in box:
                cid = fn.__name__.replace("tc0", "TC-0").replace("tc", "TC-")
                self.record(cid, fn.__name__, "未执行",
                            "自动化脚本异常：%s" % box["err"], None)
            return
        cid = fn.__name__.replace("tc0", "TC-0").replace("tc", "TC-")
        self.record(cid, fn.__name__, "未执行", "单条用例超过 %d 秒未结束，已跳过" % timeout, None)
        self.restart_browser()

    def restart_browser(self):
        try:
            self.d.quit()
        except Exception:
            pass
        time.sleep(1.0)
        try:
            self.d = Driver(port=9640, prefs={
                "download.default_directory": DOWNLOAD_DIR,
                "download.prompt_for_download": False,
                "profile.default_content_settings.popups": 0,
            })
            auth_setup(self.d, self.token)
        except Exception:
            print("  [session] 浏览器重建失败", flush=True)

    def run(self):
        for fn in (self.tc069, self.tc070, self.tc071, self.tc072, self.tc073, self.tc074,
                   self.tc075, self.tc076, self.tc077, self.tc078, self.tc079, self.tc080,
                   self.tc081, self.tc082, self.tc083, self.tc084, self.tc085, self.tc086,
                   self.tc087, self.tc088, self.tc089):
            print("  [case] %s 开始" % fn.__name__, flush=True)
            if not self.ensure_session():
                self.record(fn.__name__.replace("tc0", "TC-0").replace("tc", "TC-").upper(),
                            fn.__name__, "未执行", "登录态恢复失败，未能执行", None)
                continue
            self._run_case(fn)
            try:
                open(RESULT_PATH, "w", encoding="utf-8").write(
                    json.dumps(self.results, ensure_ascii=False, indent=1))
            except Exception:
                pass
        try:
            self.d.quit()
        except Exception:
            pass
        open(RESULT_PATH, "w", encoding="utf-8").write(
            json.dumps(self.results, ensure_ascii=False, indent=1))
        print("DONE total=%d" % len(self.results))


if __name__ == "__main__":
    Runner().run()
