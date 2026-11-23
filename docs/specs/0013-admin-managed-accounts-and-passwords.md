# Spec 0013 — 管理员开通的账号与密码

* Status: Done（2026-11-23 批准并实施，见「实施记录」）
* PRD: §2.3、§4（身份）、§8.3、§11、§12（安全）· ADR: [0029](../adr/0029-admin-managed-password-sign-in.md)（取代 ADR 0026 D3 / D4 / D11 的相应部分）、
  [0026](../adr/0026-sign-in-and-test-account.md)、0022、0005 ·
  CONTEXT 新词: 密码登录（`password` 模式）、初始密码（Initial password）、密码状态（Password status）、停用账号（Disabled account）、一次性显示（Shown once）
* 前置：[Spec 0012](0012-sign-in-and-access-onboarding.md) 工单 1–6（登录页、会话、失败锁定、权限门户「添加用户」）

## 问题

平台管理员在权限门户给同事开通了角色和页面，但这些人没有可用的密码（`local_test` 只认 `.env` 白名单），实际登不上；
Entra 还没就绪。管理员需要在门户里为每个人开账号、设初始密码、重置密码、改邮箱、停用账号，并看到每个人的账号与密码状态；
用户需要用管理员给的账号密码登录，并能自己改密码。

## 范围

做：

* `SSCC_AUTH_MODE=password`（取代 `local_test`），本机、UAT、Production 均可启用；密码只存 argon2id 哈希。
* 权限门户：添加用户时设置初始密码（默认生成）、一次性显示与复制；设置 / 重置密码；修改邮箱与姓名；停用 / 启用；
  显示账号状态、密码状态与最近登录。
* 登录卡片「设置新密码」一步（初始密码首次登录必须修改）、初始密码 7 天作废、密码规则、侧栏「修改密码」、会话失效规则。
* CLI `sscc-auth set-password`（首个 / 应急管理员）与 `sscc-auth purge-passwords`（切 Entra 后清哈希）；删除 `SSCC_TEST_ACCOUNTS`。
* Entra 首次登录改为按 `people.email` 绑定原人员记录。

不做：

* 管理员查看用户密码、可逆加密、「统一密码」。
* 自助找回密码、邮箱验证码、安全问题、用户自己改邮箱。
* MFA（ADR 0029 D13 已接受风险）、密码定期过期、复杂度组合规则、历史密码重复检查。
* SSCC 发送密码（邮件 / Teams）；物理删除人员。
* Entra 接入本身（仍为 Spec 0012 工单 7）。

## 方案

### 数据

一个 Alembic 迁移 `20261123_0002_password_sign_in`，SQLite（batch mode）与 MSSQL 都可 upgrade / downgrade。

| 对象 | 变化 |
|---|---|
| 新表 `local_credentials` | `person_oid` PK / FK `people.entra_oid`；`password_hash`（argon2id）；`kind`（`initial` · `user_set`）；`set_at`；`set_by`（管理员姓名、`system:cli` 或本人）；`expires_at`（仅 `initial`：`set_at + 7 天`；`user_set` 为空）；`row_version`（`version_id_col`） |
| `people` | 增加 `disabled_at`、`disabled_by`（可空）与 `row_version`（默认 1，**只在门户 / CLI 编辑账号时手动加 1**，不用 `version_id_col`，因为 `touch_person` 定期更新 `last_seen_at`） |
| `people.entra_oid` | 视为不透明 ID：改邮箱后 `gateway:<旧邮箱>` / `local:<旧邮箱>` 不再与邮箱对应；任何按邮箱的查找都用 `people.email` |
| `auth_sessions.revoke_reason` | 新值 `password_changed` · `password_reset` · `email_changed` · `disabled` |
| 最近登录 | 不加列：取该人员 `auth_sessions.created_at` 最大值 |
| 密码状态（派生） | `none`（无凭据）· `initial`（`kind=initial` 且未过 `expires_at`）· `initial_expired` · `user_set` |
| 配置 | 删除 `SSCC_TEST_ACCOUNTS`；新增 `SSCC_INITIAL_PASSWORD_DAYS=7`、`SSCC_PASSWORD_MIN_LENGTH=12`；`AuthMode.LOCAL_TEST` → `PASSWORD`；`uat` / `production` 下 `password` 模式要求 `cookie_secure=true` |
| `audit_events.action` | 新增 `access.password_set`、`access.user_updated`、`access.user_disabled`、`access.user_enabled`、`access.passwords_purged`、`auth.password_changed`；均以 `auth.` / `access.` 开头，自动归入「登录与权限」类。`details` 从不包含密码或哈希 |

密码规则（服务端 `sscc/identity/passwords.py` 判定，返回规则代码）：

| 规则代码 | 条件 | 提示（中 / 英） |
|---|---|---|
| `too_short` / `too_long` | 少于 12 / 多于 128 个字符 | 至少 12 个字符 / Use at least 12 characters；最多 128 个字符 |
| `contains_account` | 包含账号 `名字.姓氏`，或其中 ≥ 4 个字符的部分（不区分大小写） | 不能包含账号名 / Must not contain your account name |
| `same_as_current` | 与当前密码相同 | 不能与当前密码相同 / Must differ from the current password |
| `common` | 在内置常见密码表中（`sscc/identity/common_passwords.txt`，SecLists 前 10 000 条，MIT；不区分大小写），或去掉首尾数字 / 符号后在表中（`Password2026!` → `password`），或不同字符少于 5 个（`aaaaaaaaaaaa`）。SecLists 表中长度 ≥ 12 的只有 10 条，只做整句比对拦不住任何合规长度的密码 | 这个密码太常见，请换一个 / This password is too common; choose another |

生成规则：16 个字符，字母表去掉 `0 O o 1 l I`；后端 `secrets`（CLI），前端 Web Crypto（门户预填）；两者生成的结果都过同一套规则。

### API

所有写请求沿用 `X-SSCC-Request: 1`、请求 ID 与审计；门户接口全部 `require(Cap.MANAGE_ACCESS)`。`entra` 模式下标「仅 password」的接口返回 404。
FastAPI 默认的 422 校验错误会在 `detail[].input` 中回显提交值（现有 `/api/auth/login` 的超长密码即会回显）：新增全局
`RequestValidationError` 处理器，去掉 `input` 与 `ctx` 后再返回。

| 方法 / 路径 | 角色 | 请求 | 响应 / 错误 | 审计 |
|---|---|---|---|---|
| `GET /api/auth/config` | 公开 | — | `mode: "entra" \| "password" \| "none"`；新增 `password_min_length` | — |
| `POST /api/auth/login`（仅 password） | 公开 | `{account, password, new_password?}` | 先校验账号格式与锁定（账号锁定一律 429；来源锁定时，只放行「初始密码在该来源锁定开始之后才由管理员设置」的账号，且这类请求无论成败都只动账号计数、不解除来源锁定——D6「重置即解锁」对在同一台电脑上把自己锁住的人也成立，其他账号仍被挡住），再校验密码（未知账号、无凭据、错误密码完全相同：401 `invalid_credentials` + 第 3 次起 `attempts_left`；第 5 次 429 `locked`）。密码正确后依次：已停用 403 `account_disabled`；无授权 403 `access_not_granted`；初始密码已作废 403 `password_expired`；初始密码且未带 `new_password` 403 `password_change_required`（不建会话、不计失败）；带 `new_password` 但不需要改 422 `password_change_not_required`；规则不符 422 `password_policy` + `rule`；通过则写 `user_set` 并建会话 204 | `auth.sign_in_failed` / `auth.locked` / `auth.access_denied` / `auth.password_changed`（`forced: true`）/ `auth.signed_in` |
| `POST /api/auth/password`（仅 password） | 已登录 | `{current_password, new_password}` | 204；当前密码错误 401 `invalid_credentials`（计入该账号与来源的失败次数，可 429）；规则不符 422 `password_policy` + `rule`；成功后除当前会话外全部失效（`password_changed`） | `auth.password_changed`（`forced: false`）；失败写 `auth.sign_in_failed` |
| `GET /api/gateway/users` | Dashboard Admin | 现有 `q` | 每个用户新增 `status`（`active` · `disabled`）、`password_status`、`password_set_at`、`password_set_by`、`password_expires_at`、`last_sign_in_at`、`disabled_at`、`disabled_by`、`row_version`（账号：邮箱 / 姓名 / 状态）、`credential_row_version`（无凭据为 0）；原来授权用的版本号改名为 `access_row_version`（`PUT …/access` 的 `row_version` 填它）；删除 `bootstrap_roles` | — |
| `POST /api/gateway/users` | Dashboard Admin | `{account, display_name?, password}`（password 模式必填；entra 模式不接受） | 201 用户（不含密码）；422 域名 / 格式 / `password_required` / `password_policy`；409 `user_exists` | `access.user_added`、`access.password_set`（`reason: created`） |
| `PUT /api/gateway/users/{oid}/password`（仅 password） | Dashboard Admin | `{row_version, password}`（`credential_row_version`） | 200 用户；凭据写为 `initial`（7 天），该人员全部会话失效（`password_reset`），清除该账号的失败计数与锁定；对自己 422 `use_change_password`；规则不符 422；版本不符 409；不存在 404 | `access.password_set`（`reason: set` 或 `reset`、`expires_at`） |
| `PATCH /api/gateway/users/{oid}` | Dashboard Admin | `{row_version, email?, display_name?}` | 200 用户；邮箱格式 / 域名 422；与他人重复 409 `user_exists`；`source=entra` 的人员改邮箱 422 `email_managed_by_entra`；姓名为空 422；版本不符 409；改邮箱后该人员全部会话失效（`email_changed`） | `access.user_updated`（before / after 的邮箱与姓名） |
| `PUT /api/gateway/users/{oid}/status` | Dashboard Admin | `{row_version, enabled}` | 200 用户；停用自己 422 `cannot_disable_self`；停用最后一个启用中的 Dashboard Admin 422 `last_admin`；版本不符 409；停用后全部会话失效（`disabled`）；状态未变不写审计 | `access.user_disabled` / `access.user_enabled` |
| `PUT /api/gateway/users/{oid}/access`（已有） | Dashboard Admin | 不变 | 新增：撤销最后一个启用中的 Dashboard Admin 的管理员角色 422 `last_admin` | `access.changed` |
| 任意需登录接口 | — | — | 会话所属人员已停用：会话失效并返回 401 `account_disabled`；因停用而被吊销的会话之后同样返回 `account_disabled`（其他原因吊销为 `not_signed_in`），登录页据此提示「账号已停用」 | — |

Entra 绑定：`_adopt_gateway_placeholder` 改为按 `people.email`（不区分大小写）查找 `source ∈ {gateway, local}` 的人员，接管角色、页面组合 / Scope、
Owner 关系与会话后删除原记录（同 Spec 0012 实施记录，凭据一并删除），写 `access.identity_linked`。

### 页面

遵守 design-system.md：只用 token，无内联样式，不加副标题与解释性小字；文案全部进 `i18n/zh-CN.ts` 与 `en.ts`。

| 模块 | 内容 | 操作 | 状态表现 |
|---|---|---|---|
| 登录卡片 · 第一步 | 同 Spec 0012；`mode=password`；「测试环境」标签只在 `environment ∈ {dev, test}` 时显示；底部一行改为「忘记密码或还没有访问权限？请联系平台管理员。」 | 登录 | 新提示：`password_expired`「初始密码已过期，请联系平台管理员重置。」；`account_disabled`「账号已停用，请联系平台管理员。」 |
| 登录卡片 · 设置新密码 | 收到 `password_change_required` 后同一张卡片切换：欢迎语改为「首次登录，请设置新密码」；账号只读显示；新密码、确认新密码（都可显示 / 隐藏）；「设置并登录」；「返回」回到第一步并清空密码 | 提交 `new_password` | 焦点移到新密码框；规则错误显示在字段下（见规则表）；两次不一致「两次输入不一致」；提交中「设置中…」 |
| 侧栏身份区 | 「退出登录」旁增加「修改密码」图标按钮（仅 `password` 模式） | 打开对话框 | 侧栏收起时同样显示 |
| 修改密码对话框 | 当前密码、新密码、确认新密码 | 保存 | 当前密码错误「当前密码不正确」+ 剩余次数；锁定时禁用并显示分钟数；规则错误；成功 toast「密码已修改」「其他设备上的登录已退出」 |
| 门户 · 用户列表 | 每行在「未分配角色」之外按需显示「已停用」「未设置密码」「初始密码已作废」标签 | 选择 | — |
| 门户 · 账号区（详情卡片顶部，`Fact` 列表） | 邮箱、姓名、账号状态（启用中 / 已停用 · 谁于何时停用）、密码（未设置 / 初始密码 · 谁于何时设置 · 何时作废 / 初始密码已作废 / 用户已于何时修改）、最近登录（HKT，无则 `—`） | 「编辑」（邮箱、姓名）；「停用」/「启用」；「设置密码」/「重置密码」（对自己不显示） | 停用、启用、重置都有确认对话框；409 提示「数据已被他人修改，请刷新后重试」 |
| 编辑账号对话框 | 企业账号（后缀固定 `@csopasset.com`）、姓名 | 保存 | 域名 / 格式 / 重复就地提示；`source=entra` 时邮箱只读 |
| 设置 / 重置密码对话框 | `PasswordField`：预填生成的密码，可显示 / 隐藏、重新生成、手动改写 | 确认 → 进入一次性显示 | 规则错误就地提示 |
| 添加用户对话框 | 企业账号、姓名（同 Spec 0012）+ 初始密码（`PasswordField`，默认已生成） | 添加 → 进入一次性显示 → 关闭后选中新用户 | 同 Spec 0012 + 规则错误 |
| 一次性显示（`SecretReveal`） | 标签「只显示这一次」；账号与初始密码（等宽字体）；「复制账号和密码」（复制内容：账号、初始密码、登录地址三行） | 复制、完成 | 复制成功按钮变「已复制」；关闭后明文从前端状态清除，任何接口都取不到 |

新组件（design-system §5）：`PasswordField`（登录卡片、修改密码对话框、门户共用）与 `SecretReveal`（承载铁律 11：明文只显示一次），放在 `frontend/src/components/`。

### 调度 / CLI

* `uv run sscc-auth set-password <account> [--name NAME] [--grant-admin] [--generate]`：仅 `password` 模式；人员不存在则创建
  （`gateway:<email>`，`source=gateway`，`added_by=system:cli`）；交互输入两次密码，或 `--generate` 生成并只打印一次；按规则校验；
  写为初始密码（7 天），该人员全部会话失效并清除锁定；`--grant-admin` 授予 `dashboard_admin`（如未持有）并在已停用时重新启用。
  审计操作人 `system:cli`：`access.password_set`、`access.changed`、`access.user_enabled`（按实际变化）。从不把密码写进日志。
* `uv run sscc-auth purge-passwords [--yes]`：仅 `entra` 模式；删除全部 `local_credentials`，写 `access.passwords_purged`（只记条数）。
* 删除 `sscc-auth hash-password` 与 `sscc-auth test-accounts check`。`.gitleaks.toml` 的 `sscc-argon2id-hash` 规则保留。

## 验收标准

1. `SSCC_ENVIRONMENT=production` + `SSCC_AUTH_MODE=password` 可以启动；`SSCC_AUTH_MODE=local_test` 启动失败且提示改为 `password`；
   代码与 `.env.example` 中不再有 `SSCC_TEST_ACCOUNTS`。
2. 空库执行 `sscc-auth set-password niki.li --grant-admin` 后，niki.li 用该密码登录，被要求先设置新密码，设置后进入 Overview；
   审计有 `access.password_set` 与 `access.changed`，操作人为 `system:cli`。
3. 用初始密码登录返回 403 `password_change_required` 且没有会话 Cookie；卡片切换到「设置新密码」；提交合规新密码后登录成功；
   初始密码随即失效；审计 `auth.password_changed`（`forced: true`）。
4. 四条规则（`too_short`、`contains_account`、`same_as_current`、`common`）各返回 422 与对应规则代码，前端显示对应中 / 英文案。
5. 初始密码设置后满 7 天仍未完成首次修改：正确密码返回 403 `password_expired`，门户显示「初始密码已作废」；管理员重置后可以登录。
6. 管理员添加 `kelvin.ng`（默认生成的密码）：对话框只显示一次账号与初始密码并可复制；关闭后 `GET /api/gateway/users` 与任何接口都不含
   明文或哈希，门户显示「初始密码 · Niki Li 于 T 设置 · 于 T+7 天作废」；审计有 `access.user_added` 与 `access.password_set`。
7. kelvin 设置新密码后，门户显示「用户已于 T 修改」与最近登录时间。
8. 管理员重置 kelvin 的密码：kelvin 原有会话的下一次请求返回 401 并回到登录页；kelvin 被锁定时立即解除；kelvin 下次登录必须再设新密码。
9. 管理员重置自己的密码返回 422 `use_change_password`，账号区对自己不显示「重置密码」。
10. 用户修改密码：当前密码错误返回 401 并计入失败次数，连续 5 次返回 429；成功后另一个浏览器上下文中的会话返回 401，当前会话继续有效；
    审计 `auth.password_changed`（`forced: false`）。
11. 管理员把 kelvin 的邮箱改为 `kelvin.ng2`：旧账号无法登录，新账号用原密码可以登录；kelvin 的会话全部失效；改成他人已有的邮箱返回 409；
    改成 `x@gmail.com` 返回 422；`source=entra` 的人员改邮箱返回 422；审计记录前后邮箱。
12. 停用 kelvin：他已有的会话下一次请求返回 401 `account_disabled`；用正确密码登录返回 403 并显示「账号已停用…」；角色、页面组合、Scope
    与 Owner 关系不变；启用后用原密码登录，配置全部恢复。
13. 停用自己返回 422 `cannot_disable_self`；停用或撤销最后一个启用中的 Dashboard Admin 返回 422 `last_admin`；
    每个门户写接口用过期的 `row_version` 都返回 409。
14. 未知账号、存在但未设置密码的人员、错误密码三种情况的响应完全相同（状态码、正文），耗时同一量级。
15. `entra` 模式：`POST /api/auth/login`、`POST /api/auth/password`、`PUT /api/gateway/users/{oid}/password` 返回 404；
    改过邮箱的人员首次 SSO 登录按 `people.email` 绑定原记录；`sscc-auth purge-passwords` 删除全部凭据并写审计，在 `password` 模式下拒绝执行。
16. 测试中注入已知明文密码，`audit_events.details`、`before_digest` 的来源数据、应用日志、422 错误正文里都搜不到该明文或其哈希。
17. 页面：登录卡片两步、修改密码对话框、门户账号区与一次性显示只用 token、无内联样式；中 / 英文案无缺失；键盘可完成全部流程，
    步骤切换后焦点落在第一个输入框；1680 / 1280 / 420 三个宽度可用。

## 测试策略

* 后端：
  * 改写 `tests/test_auth.py`（`password` 模式；验收 1、3、5、10、14）。
  * 新增 `tests/test_passwords.py`（规则、生成器、哈希与耗时一致的校验）。
  * 新增 `tests/test_gateway_accounts.py`（验收 6–9、11–13，含 `row_version` 冲突、审计内容、会话失效矩阵）。
  * CLI 测试（验收 2、15 的清哈希部分）。
  * Entra 绑定测试（伪造令牌，验收 15）。
  * 迁移测试（SQLite upgrade / downgrade）。
  * 明文泄漏测试（验收 16，用 `caplog` 截获日志并扫描审计表）。
* 前端：
  * `LoginPage` 两步流程与新提示。
  * `ChangePasswordModal`。
  * Gateway 账号区、设置 / 重置、添加用户的一次性显示（关闭后不再可得）、停用确认。
  * `lib/password.ts` 生成器与前端规则。
  * zh / en key 一致。
  * `test/fixtures.ts` 改为 `password` 模式。
* 浏览器（Playwright）：
  1. 用 CLI 设置管理员，首次登录强制改密。
  2. 在门户添加 kelvin.ng 并复制密码。
  3. 换一个浏览器上下文用 kelvin 首次登录。
  4. 管理员看到「用户已于 T 修改」。
  5. 管理员重置后 kelvin 被踢出。
  6. 停用 / 启用。
  7. 三个宽度核对，键盘走查。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：迁移、`AuthMode.PASSWORD`、按 `local_credentials` 登录（暂不强制改密）、CLI `set-password --grant-admin`、删除 `SSCC_TEST_ACCOUNTS` 与旧 CLI、前端 `mode=password` 改名与「测试环境」标签条件；422 去回显处理器；同步 `CLAUDE.md` 常用命令、`README.md`、`backend/.env.example` | 批准 | 验收 1、2（不含改密步骤）、14、16（422 部分） |
| 2 | 门户：添加用户带初始密码、设置 / 重置密码、`PasswordField` / `SecretReveal`、账号区的密码状态与最近登录 | 1 | 验收 6、8、9、16 |
| 3 | 首次登录强制改密（登录卡片第二步）、初始密码 7 天作废、密码规则、侧栏「修改密码」与会话失效规则 | 1 | 验收 3、4、5、7、10 |
| 4 | 门户：编辑邮箱 / 姓名、停用 / 启用、`last_admin` / `cannot_disable_self` 保护；停用会话检查；Entra 改为按 `people.email` 绑定 | 1 | 验收 11、12、13、15（绑定部分） |
| 5 | `purge-passwords`；`entra` 模式下密码相关接口 404 | 1 | 验收 15 |
| 6 | 浏览器验收、UAT 脚本执行、文档收尾（实施记录） | 2–5 | 验收 17 + UAT AUTH-08–AUTH-15 |

## 实施记录（2026-11-23）

* 工单 1–6 全部实施。后端：`sscc/identity/passwords.py`（规则、生成、argon2id）、`sscc/identity/credentials.py`（设置密码、密码状态、
  吊销会话、最后一个管理员）、迁移 `20261123_0002_password_sign_in`（SQLite / MSSQL 均可升降，`alembic check` 无差异）、
  `sscc-auth set-password` / `purge-passwords`；前端：`PasswordField`、`SecretReveal`、`ChangePasswordModal`、登录卡片第二步、门户账号区。
* 新建人员的 ID 改为不透明的 `gateway:<随机 id>`（不再含邮箱）：避免改邮箱后再添加同一邮箱时主键冲突，也避免长邮箱超过 80 字符的主键长度。
* `last_admin` 保护只在 `password` 模式生效：其他模式下管理员角色还可能来自 Entra 应用角色或 dev 人设，服务端无法完整计数。
  由于管理员不能停用自己、也不能撤销自己的管理员角色，正常 API 路径下它几乎不可达，作为并发情况下的兜底。
* `dev` / `none` 模式下「添加用户」的密码可选（便于本地开发）；`entra` 模式不接受密码，设置密码接口返回 404。
* 浏览器核对（1680 / 420，临时数据库，不改本机 `.env`）：CLI 引导管理员 → 首次登录第二步 → 门户添加用户并一次性显示 →
  新用户首次登录改密 → 门户看到「用户已于 T 修改」与最近登录 → 重置后对方会话 401、旧密码失效、必须再改 → 停用后会话 401
  `account_disabled`、登录 403 → 启用后角色仍在 → 侧栏修改密码（`same_as_current` 提示、成功 toast）。
* 代码评审（high）后修正：
  * 「修改密码」输错当前密码返回的 401 不再被前端当作会话丢失而跳回登录页（只有 `invalid_credentials` 例外）。
  * 刚重置的账号穿过来源锁定后，成功登录不再清除该来源的计数。
  * 按邮箱查找人员不区分大小写（Registry / Entra 可能存混合大小写）。
  * 生成密码的长度取 max(16, 最小长度)；`SSCC_PASSWORD_MIN_LENGTH` 限定 8–64。
  * 管理员修改自己的邮箱时保留当前会话并改为新地址。
  * 账号编辑的 `row_version` 改为一条带条件的 UPDATE；停用或撤销管理员后在同一事务内复查「至少一个启用中的管理员」。
  * CLI 给已停用的人设置密码时给出警告。
  * 用户列表预取凭据与最近登录，不再逐行查询。
  * 新样式中的 16px 改用 `--gap`，其余字面间距待间距 token 的 ADR（design-system §11）。
* 测试：后端新增 / 改写 `test_passwords.py`、`test_auth.py`、`test_gateway_accounts.py`、`test_auth_cli.py`（含迁移升降）；
  前端新增 `passwords.test.tsx`（规则、登录两步、修改密码、门户一次性显示）。

## 未决

| 问题 | 建议 | 谁定 |
|---|---|---|
| Production 启用 `password` 模式的签字（ADR 0029 D13） | 上线前 Security Admin 在 threat-model §2.8 签字；同时确认网关只允许内网访问 | Security Admin |
| 一次性显示的复制内容是否包含登录地址 | 包含（账号、初始密码、登录地址三行），方便管理员直接转发给本人 | 需求方 |
| 常见密码表的大小 | SecLists 前 10 000 条（约 80 KB）；以后可替换为公司提供的弱密码表 | Security Admin |
| 交付初始密码时提醒「不要使用企业域密码」 | 不在界面加说明文字（铁律 10）；由管理员交付时口头提醒，UAT 脚本写入此步骤 | 需求方 |
