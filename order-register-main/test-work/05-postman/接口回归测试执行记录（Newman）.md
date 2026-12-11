# 接口自动化回归测试记录（Postman + Newman）

| 项 | 内容 |
|---|---|
| 测试对象 | 医院门诊预约挂号系统后端 REST 接口 |
| 集合文件 | `05-postman/order-register.regression.postman_collection.json`（CI 版，18 个请求） |
| 原始集合 | `05-postman/order-register.postman_collection.json`（手工调试版，11 个请求） |
| 运行器 | Newman 6.2.3 + newman-reporter-htmlextra |
| 执行脚本 | `auto/run_postman.py`（初始化验证码 → 注入变量 → 执行 → 归档 → 清理） |
| 执行时间 | 2026-11-09 21:28 |
| 执行结果 | **18 个请求 / 44 条断言 / 0 失败**，总耗时 4.6s（接口平均响应 45ms，最快 18ms，最慢 110ms） |

## 1. 为什么要单独做一份「CI 版」集合

原始集合是手工用的：验证码要人肉去 `redis-cli get <captchaId>` 拿 4 位码再填进变量，无法在命令行一次跑完，**因此此前只有 .json 文件、没有运行证据**。

CI 版解决了这个断点：

1. 登录请求的 `captchaId` / `code` 改为从环境变量读，不再在集合里现场初始化；
2. 由 `auto/run_postman.py` 预先调用 `/zwz/common/captcha/init` 拿 `captchaId`，再用 `redis-cli` 取码，通过 `--env-var` 注入（验证码 TTL 2 分钟，脚本在 5 秒内完成运行）；
3. 每个请求都补了 `pm.test` 断言（原集合只有 `console.log`，无法判定通过与否）；
4. 运行结束后自动删除本次创建的号源与订单，不污染演示数据。

## 2. 用例覆盖

| 分组 | 请求 | 关键断言 |
|---|---|---|
| 01 认证 | 管理员登录、患者登录、未带令牌访问医生列表、当前用户信息 | 登录返回非空 `accessToken`；未认证请求被拒绝；取到 `userId` 供后续归属校验 |
| 02 医生与号源 | 医生分页查询、放号（上午 2 个号）、号源查询 | 放号返回「放号成功」；**不带 `step` 调用号源查询不再 500（BUG-007 回归）**；取到两个可用号源 |
| 03 患者预约 | 预约 A、重复预约 A、预约 B、我的挂号、患者调用全量查询 | **重复预约被拦截（BUG-002/009 回归）**；`getMyOrderList` 与 `getByPage` 返回记录 `userId` 全部等于当前用户（**BUG-005 回归**） |
| 04 付款与取消 | 付款 A、重复付款 A、取消 B、取消后查号源、重复取消 B | **重复付款/重复取消被拦截（BUG-004 回归）**；**取消后号源 `order_flag` 由 1 恢复为 0（BUG-001 回归）** |
| 05 权限边界 | 患者调用放号接口 | 只记录不断言——用于复现未修复的 BUG-024 |

## 3. 逐条执行结果

| # | 请求 | 状态码 | 响应耗时 | 断言 | 结果 |
|---|---|---|---|---|---|
| 1.1 | 管理员登录 | 200 | 110ms | 3/3 | 通过 |
| 1.2 | 患者登录 | 200 | 96ms | 3/3 | 通过 |
| 1.3 | 未带令牌访问医生列表 | 200（业务拒绝） | 22ms | 2/2 | 通过 |
| 1.4 | 当前用户信息 | 200 | 20ms | 2/2 | 通过 |
| 2.1 | 医生分页查询 | 200 | 33ms | 3/3 | 通过 |
| 2.2 | 放号（上午 2 个号） | 200 | 41ms | 2/2 | 通过 |
| 2.3 | 号源查询（取可用号源） | 200 | 30ms | 3/3 | 通过 |
| 3.1 | 预约号源 A | 200 | 35ms | 2/2 | 通过 |
| 3.2 | 重复预约同一号源 | 200（业务拒绝） | 28ms | 2/2 | 通过 |
| 3.3 | 预约号源 B | 200 | 33ms | 1/1 | 通过 |
| 3.4 | 我的挂号 | 200 | 40ms | 4/4 | 通过 |
| 3.5 | 患者调用全量订单查询 | 200 | 31ms | 2/2 | 通过 |
| 4.1 | 订单 A 付款 | 200 | 29ms | 2/2 | 通过 |
| 4.2 | 订单 A 重复付款 | 200（业务拒绝） | 20ms | 3/3 | 通过 |
| 4.3 | 订单 B 取消 | 200 | 28ms | 2/2 | 通过 |
| 4.4 | 取消后查号源恢复 | 200 | 18ms | 3/3 | 通过 |
| 4.5 | 订单 B 重复取消 | 200（业务拒绝） | 21ms | 3/3 | 通过 |
| 5.1 | 患者调用放号接口 | 200 | 19ms | 1/1（仅连通性） | 通过（但暴露 BUG-024） |

## 4. 本次运行的两个结论

### 4.1 已修复缺陷未回退（正面结论）

一次运行同时验证了 6 个已修复缺陷的正确行为，说明修复在真实 HTTP 链路上生效、且彼此没有互相破坏：

| 缺陷 | 回归方式 | 结果 |
|---|---|---|
| BUG-001 取消不恢复号源 | 取消后用管理员令牌查号源，断言 `orderFlag === 0` | 通过 |
| BUG-002 并发超卖 / BUG-009 重复预约 | 同一患者重复预约同一号源，断言业务失败且提示匹配「重复预约\|手慢」 | 通过 |
| BUG-004 重复付款/重复取消 | 二次付款、二次取消均断言失败且提示「已付款」「已取消」 | 通过 |
| BUG-005 订单越权 | 患者调用 `getByPage` 与 `getMyOrderList`，断言每条记录 `userId` 均为本人 | 通过 |
| BUG-007 `step` 为空 NPE | 号源查询不带 `step` 参数，断言返回 200 且业务成功 | 通过 |

### 4.2 BUG-024 再次实证（负面结论，未修复）

5.1 用**患者令牌**调用管理员接口 `POST /zwz/doctorScheduling/addNumber`，返回：

```
success = true    message = "放号成功"
```

患者账号成功新增了 1 个号源（运行后被清理）。这与 TC-113 的结论一致，**接口层完全没有角色校验**；根因在 `MySecurityMetadataSource` 用菜单 key 匹配 REST URL，实际匹配不上。建议统一补 URL→ROLE 映射（详见缺陷清单 BUG-024）。

## 5. 复现方式

```bash
# 1) 安装依赖（仅首次）
cd test-work/05-postman/npm
npm i newman@6.2.3 newman-reporter-htmlextra

# 2) 一键运行（自动生成验证码、注入变量、执行、清理）
cd test-work/auto
python run_postman.py            # 默认日期 2027-05-08
python run_postman.py 2027-06-01 # 也可指定日期

# 3) 查看报告
#    test-work/05-postman/newman/newman-report.html   ← 图形化报告（可逐请求展开）
#    test-work/05-postman/newman/newman-report.json   ← 机器可读，CI 可解析
#    test-work/05-postman/newman/summary.json         ← 本次运行汇总
```

> 环境提示：宿主机设置了 `HTTP_PROXY`，脚本内部已 `trust_env` 式地清除代理并设 `NO_PROXY=127.0.0.1,localhost`，否则 Newman 访问本机接口会被代理接管返回 502。

## 6. 产物清单

| 文件 | 说明 |
|---|---|
| `05-postman/order-register.regression.postman_collection.json` | CI 版集合（18 请求 + 44 断言 + 变量链式传递） |
| `05-postman/order-register.postman_collection.json` | 手工调试版集合（保留原始设计） |
| `05-postman/newman/newman-report.html` | Newman HTML 报告（本次运行证据） |
| `05-postman/newman/newman-report.json` | Newman JSON 报告 |
| `05-postman/newman/summary.json` | 运行汇总（请求数/断言数/失败数/耗时） |
| `auto/run_postman.py` | 运行器脚本 |
