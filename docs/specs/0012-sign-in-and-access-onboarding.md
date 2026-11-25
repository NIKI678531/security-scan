# Spec 0012 — 登录页与访问开通

* Status: Approved（2026-11-20，需求方要求按原型与本 spec 实施；同日第六轮评审按 ResearchFlow 登录页修订）。工单 1–6 已实施，见「实施记录」。
  `local_test` 测试账号白名单与「不做修改密码」由 [Spec 0013](0013-admin-managed-accounts-and-passwords.md)（Done，2026-11-23）取代；
  四角色、页面组合（`user_access.pages`）与权限门户名称由 [Spec 0015](0015-three-roles-configurable-permissions.md)（ADR 0031，2026-11-24）取代——改为三个角色、可调整功能、数据范围规则与「管理后台」
* PRD: §2.2–§2.3、§4（身份）、§9（安全）· ADR: [0026](../adr/0026-sign-in-and-test-account.md)（Accepted）、0010、0022、
  [0027](../adr/0027-owner-access-to-reports-and-audit.md)、0024 D15 ·
  CONTEXT 新词: 登录页（Sign-in page）、测试账号（Test account）、`local_test` 模式、未分配角色（No role）
* 原型：[docs/design/prototype/index.html](../design/prototype/index.html) `#login`；侧栏身份区；权限门户「添加用户」
* 参考：csop-ai/ResearchFlow `frontend/src/pages/Auth.jsx`、`frontend/src/components/LoginCard/index.jsx`、
  `backend/app/routers/auth.py`（登录、失败锁定）、`backend/app/utils/microsoft_auth.py`、《用户使用手册》§3–§4

## 问题

CSOP 员工要用自己的 `@csopasset.com` 企业账号进入 SSCC，系统才能按真实身份给出角色、页面与 Application 范围并写审计；
目前本地模式免登录、v2 只有「公司 SSO 按钮」一句话，测试阶段也没有可用的测试账号，管理员也无法在权限门户为新同事开通权限。

## 范围

做：

* `/login` 登录页（中 / 英，结构同 ResearchFlow 登录卡片）、全局登录守卫与回跳、退出登录、会话过期、未开通权限的拒绝提示。
* 测试阶段的 `local_test` 登录模式与首个测试账号 `niki.li@csopasset.com`（平台管理员）。
* 失败计数与 15 分钟锁定、登录相关审计事件。
* 权限门户「添加用户」与「未分配角色」状态；授权本身沿用 Spec 0010 的角色 / 页面组合 / Application Scope 编辑与预览。
* 卡片中的「使用 Microsoft 账号登录」按钮：本期禁用并标「即将开放」；Entra ID 接入作为后续工单，同一页面启用。

不做（ResearchFlow 有、SSCC 不做）：

* 自助注册、邀请码、邮箱验证码、找回 / 修改密码、多因素认证（生产由 CSOP 统一身份平台负责）。
* 把 access / refresh token 存在 `localStorage`；设备指纹与刷新令牌。
* 反爬虫（工作量证明、重放保护）；由网关与速率限制替代。
* 在 SSCC 保存企业密码；生产环境启用测试账号。

## 方案

### 数据

| 对象 | 变化 |
|---|---|
| 测试账号白名单 | 不入库。`SSCC_TEST_ACCOUNTS`（`.env` / Key Vault）为 JSON 数组：`email`、`display_name`、`password_hash`（argon2id）、`roles`。仓库只放示例结构，不放任何哈希 |
| `people` | 增加 `source`（`entra` / `gateway` / `registry`）、`added_by`、`added_at`；「添加用户」创建 `source=gateway` 的记录，`entra_oid` 为空，首次 SSO 登录时按邮箱绑定 |
| `user_roles` / 页面组合 / Scope | 不变（Spec 0010、ADR 0027）。没有任何授权的人显示「未分配角色」，且不能建立会话 |
| 失败计数 | 数据库 `auth_attempts`（标识哈希、来源哈希、次数、`locked_until`），成功登录删除记录；锁定过期后清零（同 ResearchFlow `FailedLogin`） |
| `audit_events.action` | 新增 `auth.signed_in`、`auth.sign_in_failed`、`auth.locked`、`auth.access_denied`（身份有效但未开通）、`auth.signed_out`、`auth.session_expired`、`access.user_added`；`details` 记录 `auth_mode`、账号与来源的带密钥哈希（`secret_fingerprint_key`），从不记录密码 |

### API

| 方法 / 路径 | 角色 | 请求 | 响应 / 错误 | 审计 |
|---|---|---|---|---|
| `GET /api/auth/config` | 公开 | — | `{mode: "entra" \| "local_test" \| "none", domain: "csopasset.com", microsoft_enabled: bool}`；不含任何业务或用户数据 | — |
| `POST /api/auth/login` | 公开（仅 `local_test`） | `{account, password}`；`account` 可为 `first.last` 或完整邮箱 | 204 + 会话 Cookie（`HttpOnly; Secure; SameSite=Lax`，8 小时）；401 `invalid_credentials`「登录失败，请检查用户名/邮箱和密码」（未知账号与错误密码相同）；422 `domain_not_allowed`；403 `access_not_granted`（身份有效但没有任何角色 / 页面）；429 `locked` + `retry_after`（第 5 次失败起 15 分钟）；其他模式 404 | `auth.signed_in` / `auth.sign_in_failed` / `auth.locked` / `auth.access_denied` |
| `POST /api/auth/logout` | 已登录 | — | 204，会话立即失效 | `auth.signed_out` |
| `GET /api/me` | 已登录 | — | 现有字段 + `email`、`auth_mode`、`session_expires_at`；未登录 401 | — |
| `POST /api/gateway/users` | Dashboard Admin | `{email, display_name?}` | 201 新用户（无角色）；422 域名不符；409 已存在 | `access.user_added` |
| Entra（后续） | — | MSAL 授权码 + PKCE；API 校验 JWT（`iss` / `tid` 租户、`aud`、`exp`、UPN 域名） | 首次登录写 / 绑定 `people`；无授权同样 403 `access_not_granted` | `auth.signed_in`（`auth_mode=entra`） |

配置校验：`environment ∈ {uat, production}` 且 `auth_mode=local_test` 时启动失败（同 `dev`）；`local_test` 下 `SSCC_TEST_ACCOUNTS` 为空时启动失败。
锁定策略：同一标识或同一来源连续 5 次失败锁定 15 分钟；成功登录清零。

### 页面

遵守 design-system.md；颜色、字号只用 token（ADR 0026 新增 `--on-brand*`）；无内联样式。结构对照 ResearchFlow 登录卡片。

| 模块 | 内容 | 操作 | 状态表现 |
|---|---|---|---|
| 背景 | 全屏 `--brand-strong`；严重度图形场，加载时卡片周围一圈涟漪式变为对勾（对应 ResearchFlow 的 Prism 背景） | 无 | `aria-hidden`；减少动态效果时直接终态；≤ 719px 隐藏图形场 |
| 语言切换 | 页面右上角，中文 / EN | 切换后保留已输入的内容 | — |
| 卡片头 | SSCC 标识 │「SSCC」；欢迎语「欢迎回来，请使用 CSOP 企业账号登录」；`local_test` 时右上角「测试环境」标签 | — | — |
| 用户名 / 邮箱 | 输入框，占位「名字.姓氏@csopasset.com」 | 回车提交 | 空：「请输入企业账号」；其他域名：「只支持 @csopasset.com 企业账号」；非法字符提示 |
| 密码（仅 `local_test`） | 密码框（占位「请输入密码」）+ 显示 / 隐藏按钮 | 回车提交 | 空：「请输入密码」；失败后清空并聚焦 |
| 提示区（按钮上方） | 错误「登录失败，请检查用户名/邮箱和密码。」；第 3 次起「再失败 n 次，账号将锁定 15 分钟。」；锁定「登录失败次数过多，账号已锁定，请在 n 分钟后重试。」；未开通「账号尚未开通 SSCC 访问权限，请联系平台管理员在权限门户开通。」；退出后「已退出登录。」；过期后「登录已过期，请重新登录。」 | — | `aria-live`；无内容时不占位 |
| 登录按钮 | 「登录」 | 提交 | 提交中「登录中…」并禁用；锁定期间禁用 |
| 分隔线 + Microsoft | 「或」；「使用 Microsoft 账号登录」 | 跳转 SSO | Entra 未配置时禁用并标「即将开放」；启用后隐藏密码框 |
| 开通指引（卡片底部） | 「还没有访问权限？请联系平台管理员在权限门户开通。」（对应 ResearchFlow「还没有账号？立即注册」） | — | — |
| 机构名 | 页面底部「CSOP Asset Management · 内部系统」 | — | — |
| 侧栏身份区 | 头像、姓名、邮箱、「退出登录」图标按钮 | 退出 | 侧栏收起时只显示头像与按钮 |
| 权限门户「添加用户」 | 对话框：企业账号（后缀固定）、姓名（按账号自动生成，可改） | 添加 → 选中新用户 → 勾选角色 / 页面 / 范围 → 预览变更 → 应用 | 域名错误、重复账号就地提示；列表中新用户显示「未分配角色」 |

### 调度 / CLI

* `uv run sscc-auth hash-password`：交互输入密码，输出 argon2id 哈希，供写入 `.env` / Key Vault；不回显、不写日志。
* `uv run sscc-auth test-accounts check`：校验 `SSCC_TEST_ACCOUNTS` 结构与域名。

## 验收标准

1. 未登录访问 `/`、`/findings`、`/applications/...` 等任意地址都进入 `/login`；登录成功后回到原地址。
2. 用户名 / 邮箱可输入 `niki.li` 或 `Niki.Li@csopasset.com`，均识别为 `niki.li@csopasset.com`；`x@gmail.com` 在提交时被拒绝，
   提示「只支持 @csopasset.com 企业账号」，且不触发密码校验与失败计数。
3. 未知账号与错误密码提示都是「登录失败，请检查用户名/邮箱和密码。」；连续 5 次失败后按钮禁用并显示剩余分钟数，15 分钟后恢复；
   每次失败与锁定各有一条审计，审计中没有密码。
4. 测试账号登录后为平台管理员：四个业务页面与权限门户可见，全部 Application；侧栏显示 Niki Li 与邮箱。
5. 退出登录后回到 `/login` 并提示「已退出登录。」；浏览器后退、刷新都不显示业务页面；会话 Cookie 失效（API 返回 401）。
6. 会话超过 8 小时后的下一次路由或 API 请求回到 `/login` 并提示「登录已过期，请重新登录。」，并写 `auth.session_expired`。
7. `SSCC_ENVIRONMENT=uat|production` 且 `SSCC_AUTH_MODE=local_test` 时进程启动失败（配置测试）；仓库中搜不到测试密码明文或哈希（Gitleaks + grep）。
8. 身份有效但没有任何角色 / 页面的账号不能登录：返回 403，登录页显示「账号尚未开通…」，写 `auth.access_denied`；不建立会话。
9. 权限门户添加 `kelvin.ng`：列表新增「Kelvin Ng · 未分配角色」并被选中；重复添加返回 409；`x@gmail.com` 被拒绝；写 `access.user_added`。
10. Entra 未配置时「使用 Microsoft 账号登录」禁用且有「即将开放」说明；`GET /api/auth/config` 返回 `microsoft_enabled=false`。
11. 登录页：只用 token、无内联样式；Tab 顺序为语言 → 用户名 / 邮箱 → 密码 → 显示密码 → 登录；焦点可见；中 / 英文案无缺失；
    320px 宽可用；`prefers-reduced-motion` 下无动画。

## 测试策略

* 后端：`local_test` 登录成功 / 失败 / 锁定 / 解除、域名拒绝、未开通 403、未知账号与错误密码响应一致（状态码、正文与耗时量级）、
  会话过期、退出后 401、配置校验（UAT / Production 拒绝）、审计事件内容不含密码、`POST /api/gateway/users` 权限与 409 / 422。
* 前端：登录守卫与回跳、表单校验、锁定倒计时、语言切换保留输入、提示区各状态、侧栏身份区；zh / en 两套渲染无未翻译 key。
* 浏览器：1680 / 1280 / 420 三个宽度核对登录页；键盘走查；减少动态效果。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：`local_test` 模式、`POST /api/auth/login`、会话、`GET /api/me`、前端 `/login` + 守卫 + 回跳、侧栏身份区 | — | 验收 1、2、4 |
| 2 | 失败计数与 15 分钟锁定、`auth.*` 审计 | 1 | 验收 3 |
| 3 | 退出登录、会话过期 | 1 | 验收 5、6 |
| 4 | 配置校验、`sscc-auth` CLI、Gitleaks 规则 | 1 | 验收 7 |
| 5 | 未开通权限的 403 与提示 | 1 | 验收 8 |
| 6 | 权限门户「添加用户」与「未分配角色」 | 1、Spec 0010 工单 7 | 验收 9 |
| 7 | Entra ID（OIDC + PKCE / MSAL）：启用 Microsoft 按钮、隐藏密码框、`tid` 校验、`oid` 绑定 | 1、租户应用注册 | 验收 10 + 浏览器 + 后端 JWT 测试 |
| 8 | PRD / threat-model / CONTEXT / UAT 脚本同步 | 批准 | 文档评审 |

## 实施记录（2026-11-20）

* 工单 1–6 已实施：`SSCC_AUTH_MODE=local_test`；`POST /api/auth/login` / `logout`、`GET /api/auth/config`；
  会话为 HttpOnly Cookie（`auth_sessions` 只存 token 的带密钥哈希，8 小时绝对时长）；失败计数按账号与来源的带密钥哈希
  记在 `auth_attempts`，第 3 次失败起返回剩余次数，5 次锁定 15 分钟；写请求必须带 `X-SSCC-Request: 1`；
  `sscc-auth hash-password` 生成 argon2id 哈希，`sscc-auth test-accounts check` 校验配置；`uat` / `production` 下
  `dev` / `none` / `local_test` 启动失败。
* 权限门户「添加用户」创建 `gateway:<email>` 占位记录：测试账号登录按邮箱直接使用它；首次 Entra 登录按邮箱接管占位记录的角色、
  页面组合 / Scope 与 Owner 关系后删除占位，写审计 `access.identity_linked`。
* Gitleaks：`.gitleaks.toml` 增加 `sscc-argon2id-hash` 规则，提交中出现完整 argon2id 哈希即报警。
* 工单 7（Entra）未实施：等待租户应用注册；Microsoft 按钮保持禁用。工单 8 的文档同步随本次提交完成。

## 未决

| 问题 | 建议 | 谁定 |
|---|---|---|
| 「CSOP 内部登录平台」是否即 Microsoft Entra ID（`csopasset.com` 租户，与 ResearchFlow 的 `MICROSOFT_TENANT_ID` 同一租户）？应用注册由谁申请？ | 按 Entra 设计；IT 申请应用注册与 `SSCC.*` 应用角色 | IT Head |
| 测试密码为 7 位纯数字（明文只在需求沟通与本机 `.env` 的哈希来源中，不入库） | 只用于本机；任何共享环境（含 UAT）前更换为 ≥ 14 位随机密码或直接改用 Entra | Security Admin |
| UAT 是否允许 `local_test`？ | 不允许（与 `dev` 相同）；UAT 用 Entra | Security Admin |
| 会话时长：8 小时绝对时长是否加 30 分钟空闲超时？ | 先只做 8 小时绝对时长；空闲超时随 Entra 一起评估 | Security Admin |
| 测试账号是否需要多角色以演示「查看身份」切换？ | 保持单一平台管理员；原型中的「查看身份」仅为评审工具 | 需求方 |
