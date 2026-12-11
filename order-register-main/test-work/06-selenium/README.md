# UI 自动化 — 说明与实测状态

> **状态（2026-11-09 实测）**：已跑通 **9 条流程，8 通过 / 1 失败**，失败项为真实缺陷 BUG-039（患者角色无菜单权限）。
> 详细结果见 [`UI自动化执行记录.md`](./UI自动化执行记录.md)。

## 1. 一个重要前提：本机 Selenium 客户端与该 ChromeDriver 不兼容

| 组合 | 结果 |
|---|---|
| Selenium 4.52 + ChromeDriver 157.0.8103.38 + Chrome 157.0.8103.38 | 会话创建后执行第一条命令即报 `unhandled request`；指定 `binary_location` 后又变成 `SessionNotCreatedException: Failed to create Chrome process` |
| 极简 W3C 协议客户端（`../auto/w3c.py`）+ 同一 ChromeDriver | **正常**，9 条流程全部可执行 |

原因：ChromeDriver 157 未实现 Selenium 4.5x 调用的若干新端点，而 W3C WebDriver 协议本身是完全兼容的。因此本项目的 UI 自动化**用 `auto/w3c.py`（约 180 行的 HTTP/JSON 客户端）直接驱动 chromedriver**，不引入 Selenium 依赖。

> `test_core_regression.py` 保留了 Selenium 写法的版本（`pytest` + WebDriverWait），作为「标准写法」参考；
> 实际执行用的是 `../auto/run_ui.py`。

## 2. 已更新的内容（2026-11-09）

- **测试账号**：原脚本用 `user1`，该账号在当前库中不存在。已改为 `admin` 与 `17859654121`（普通患者），口令从环境变量读，默认值见 `base.py` 顶部的 `ADMIN` / `PATIENT`。
- **驱动路径**：改为 `../auto/chromedriver.exe`（157.0.8103.38，与 Chrome 完全一致）。
- **代理**：Chrome 启动参数加 `--no-proxy-server`，否则宿主机系统代理会接管 localhost 请求导致页面打不开。
- **登录态注入**：`base.py` 保留「真实走验证码登录」用于验证登录链路；批量页面用例改用 `run_ui.py` 的 `auth_setup()`（把 token 写入 localStorage 后整页重载），避免每条用例过一次验证码。

## 3. 验证码怎么处理

图形验证码存在 Redis（`key = captchaId`，`value` = 4 位码，TTL 2 分钟），前端图片 `src` 形如 `/zwz/common/captcha/draw/{captchaId}`。

脚本做法：从 `<img>` 的 `src` 提取 `captchaId` → `redis-cli get <captchaId>` 取码 → 填入验证码框。比 OCR 稳定，且不依赖图像识别精度。

> 若 `redis-cli` 不可用，可在 `base.py` 换 OCR（如 ddddocr），或临时关闭验证码。

## 4. 运行方式

```bash
# 推荐：W3C 客户端版（实测可跑）
cd test-work/auto
python run_ui.py

# 参考：Selenium 写法（本机受 §1 的兼容问题影响，仅作代码示例）
cd test-work/06-selenium
pip install selenium pytest
pytest test_core_regression.py -v
```

## 5. 关键坑（复现时会踩）

1. **hash 路由不能只改 hash**：`window.location.hash='#/xxx'` 不会重新执行 Vue 挂载，动态路由注册不上，页面空白。必须 `hash + location.reload()`（见 `run_ui.py: open_page`）。
2. **登录会顶掉旧令牌**：同一账号重复登录时旧 token 失效，所以「接口取 token → UI 登录」的顺序会拿到废令牌，必须**先 UI 登录、再取 token**。
3. **点击器选择器**：按文字点击时不能用 `document button` 这种写法（`document` 不是元素），要按 `root==='document'` 分支分别调 `document.querySelectorAll`。
4. **列会被隐藏**：iview 固定列带 `ivu-table-hidden`，取按钮时要用 `offsetParent !== null` 过滤。
