# -*- coding: utf-8 -*-
"""接口测试辅助：登录/鉴权/请求/SQL 查询（不依赖浏览器）"""
import json
import os
import subprocess
import time

import requests

API = "http://127.0.0.1:8081"
REDIS_CLI = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
MYSQL = r"C:/Program Files/MySQL/MySQL Server 8.4/bin/mysql.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = {}


def redis_cmd(*args):
    out = subprocess.check_output([REDIS_CLI] + list(args)).decode(errors="ignore").strip()
    return out


def redis_get(key):
    v = redis_cmd("get", key)
    return None if v in ("", "(nil)", "(nil)\n") else v


def sql(query):
    out = subprocess.check_output(
        [MYSQL, "-uroot", "-p123456", "-D", "order", "-N", "-e", query],
        stderr=subprocess.DEVNULL).decode(errors="ignore")
    return [line.split("\t") for line in out.strip().splitlines() if line.strip()]


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def init_captcha():
    r = requests.get(API + "/zwz/common/captcha/init", timeout=15).json()
    return r.get("result")


def login(username, password):
    """登录并返回 accessToken"""
    cid = init_captcha()
    code = redis_get(cid)
    r = requests.post(API + "/zwz/login", data={
        "username": username, "password": password,
        "captchaId": cid, "code": code}, timeout=15)
    return r


TOKENS = {}


def get_token(username="admin", password="123456", refresh=False):
    if not refresh and TOKENS.get(username):
        return TOKENS[username], 200, {"cached": True}
    r = login(username, password)
    try:
        body = r.json()
        token = body.get("result") if isinstance(body.get("result"), str) else None
        if token:
            TOKENS[username] = token
        return token, r.status_code, body
    except Exception:
        return None, r.status_code, r.text[:200]


def req(method, path, token=None, data=None, params=None, timeout=20, retry_user=None):
    headers = {}
    if token:
        headers["accessToken"] = token
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    r = requests.request(method, API + path, headers=headers, data=data, params=params, timeout=timeout)
    try:
        body = r.json()
    except Exception:
        body = r.text[:300]
    # token 被顶掉（其他会话登录同一账号）时自动重登重试一次
    if retry_user and isinstance(body, dict) and body.get("code") == 401:
        tok, _, _ = get_token(retry_user, refresh=True)
        if tok:
            headers["accessToken"] = tok
            r = requests.request(method, API + path, headers=headers, data=data, params=params, timeout=timeout)
            try:
                body = r.json()
            except Exception:
                body = r.text[:300]
    return r.status_code, body


def A(method, path, data=None, params=None, **kw):
    """以 admin 身份请求（自动重登）"""
    tok = get_token("admin")[0]
    return req(method, path, tok, data, params, retry_user="admin", **kw)


def save(tc, title, expected, actual, status, bug=None):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "bug": bug}
    print("### %s %s | %s" % (tc, status, actual))


def dump(name):
    p = os.path.join(HERE, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("RESULTS ->", p)
