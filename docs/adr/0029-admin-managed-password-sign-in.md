# ADR 0029 — 管理员开通的账号密码登录（过渡期正式登录方式）

* Status: Accepted（2026-11-23，需求方三轮 grill 后确认 D1–D14，随 [Spec 0013](../specs/0013-admin-managed-accounts-and-passwords.md) 批准）
* Related: [ADR 0026](0026-sign-in-and-test-account.md)、[ADR 0022](0022-v2-page-boundaries-and-access.md)、
  [ADR 0010](0010-local-single-node-mode.md)、[ADR 0005](0005-append-only-audit-hash-chain.md)、
  [Spec 0010](../specs/0010-v2-functional-scope-and-page-access.md)、[Spec 0012](../specs/0012-sign-in-and-access-onboarding.md)、
  [threat-model.md](../threat-model.md)
* Supersedes（部分）：
  * ADR 0026 D3 中「测试阶段 `local_test`：只接受配置中的测试账号白名单、在 UAT / Production 启动时被拒绝」——由本 ADR D1、D10 取代；
    「目标是 Entra，SSCC 不接收、不保存企业密码」改为「Entra 就绪后切换」（D12）。
  * ADR 0026 D4「首个测试账号由 `.env` 白名单提供」——由 D10 取代。
  * ADR 0026 D11 与 Spec 0012「不做」中的「找回 / 修改密码」——由 D5、D6 取代（只做修改与管理员重置，仍不做自助找回）。
  * ADR 0026 其余各条（只接受 `@csopasset.com`、登录只证明身份、未开通 403、失败锁定、会话、审计、登录页视觉）继续有效。

## Context

* Spec 0012 实施后，权限门户「添加用户」加进来的人有了角色与页面授权，但 `local_test` 只认 `.env` 中的 `SSCC_TEST_ACCOUNTS`
  （`backend/sscc/api/auth.py`），这些人没有可用的密码，实际无法登录；`local_test` 在 UAT / Production 启动即失败。
* Entra 应用注册（Spec 0012 工单 7）仍在等待 IT，没有确定时间。
* 需求方（2026-11-23）：平台管理员在权限门户为每个人配置账号与密码（可一键生成）；人员用管理员配好的账号密码登录；
  邮箱与密码可以修改，用户可以自己改密码；管理员在门户里能看到用户的账号与密码情况。
* 「管理员能看到用户新设的密码」与铁律 11（Secret 只存脱敏值和带密钥 hash）冲突：argon2id 是单向哈希，无法还原；
  若改为可逆加密，管理员可冒用任何人登录，审计中的「谁做的」失去意义，用户在其他系统复用的密码也会随之泄露。
  grill 中需求方改为采用「只显示一次 + 密码状态」（D2）。

## Decision

1. **过渡期正式登录方式。** 新增 `SSCC_AUTH_MODE=password`，取代 `local_test`；本机、UAT、Production 都允许启用。
   旧值 `local_test` 不再接受，启动失败并提示改为 `password`。`dev` / `none` 仍只能用于 `dev` / `test` 环境。
2. **只存哈希，明文只显示一次。** 密码只以 argon2id 哈希保存在数据库。管理员生成或重置密码时，明文只在当次对话框中显示一次
   （可复制），关闭后任何人（包括管理员、运维、数据库）都无法再取得。管理员在门户看到的是账号（邮箱）与**密码状态**：
   未设置 / 初始密码（何时由谁设置、何时作废）/ 初始密码已作废 / 用户已于何时修改。不做可逆加密，不提供「查看密码」。
3. **初始密码。** 管理员为每个人设置初始密码：默认由界面随机生成 16 位（去掉易混字符），也可以手动输入，都按 D8 校验。
   初始密码（含重置后的密码）**首次登录必须修改**；设置后 7 天未用于完成首次修改即作废，需要管理员重置。
   不提供「统一密码」：一个人知道就等于所有账号暴露。
4. **邮箱只由管理员修改。** 邮箱即登录账号，也是将来与 Entra 绑定的依据。只有 Dashboard Admin 能在门户修改，仍只接受
   `@csopasset.com`，不能与他人重复；修改后该人员全部会话失效，写审计。用户本人不能改自己的邮箱（SSCC 没有邮箱验证通道）。
   姓名同样由管理员在门户修改。
5. **用户改密码的位置。** 首次登录（以及重置后再次登录）时，登录卡片在密码校验通过后切换为「设置新密码」一步，设置成功才建立会话；
   平时在侧栏身份区「修改密码」，需输入当前密码。登录页不另设「修改密码」入口（它与登录后修改能力相同，却多一个猜密码的入口）。
6. **忘记密码由管理员重置。** 登录卡片底部提示「忘记密码？请联系平台管理员重置。」。管理员重置即设置新的初始密码（D3），
   同时清除该账号的失败计数与锁定。不做自助找回、邮箱验证码或安全问题。
7. **停用 / 启用。** 门户为每个人提供停用开关：停用后保留角色、页面组合、Application Scope 与 Owner 关系，禁止登录，
   现有会话立即失效；启用后原配置恢复生效。不做物理删除（审计、Owner、角色记录都引用人员）。
8. **密码规则（NIST SP 800-63B）。** 12–128 个字符；不能包含账号名（`名字.姓氏` 或其中 ≥ 4 个字符的部分）；不能与当前密码相同；
   不能是常见弱密码（内置常见密码表）。不要求混合字符类型，不定期强制过期。规则在服务端判定，前端只做同样的提前提示。
9. **会话失效规则。** 用户自己修改密码：除当前会话外的其他会话失效。管理员重置密码、修改邮箱、停用账号：该人员全部会话失效。
   会话本身仍按 ADR 0026 D8（8 小时绝对时长、HttpOnly Cookie）。
10. **首个管理员与 `.env` 白名单。** 删除 `SSCC_TEST_ACCOUNTS`（含 `sscc-auth hash-password` / `test-accounts check`）。
    首个或应急管理员用 CLI 设置：`uv run sscc-auth set-password <email> --grant-admin`（CLI 是铁律 5 允许的写入路径），
    设置为初始密码（首次登录必须修改），写审计，操作人记为 `cli`。所有环境通用；Production 执行需走受控运维。
11. **开通流程。** 「添加用户」对话框同时设置初始密码（默认已生成，可重新生成、显示、复制或改为手动输入）；保存后显示一次
    「账号 + 初始密码」并可一键复制。SSCC 不发送密码，由管理员通过 Teams 或当面交给本人。已存在但没有密码的人员（包括 Registry
    导入的 Application Owner）在门户显示「未设置密码」，可直接「设置密码」。
12. **切换到 Entra。** Entra 就绪后整体切换 `SSCC_AUTH_MODE=entra`：密码登录与修改接口返回 404，登录卡片隐藏密码框、启用 Microsoft
    按钮；用户首次 SSO 登录按 `people.email` 绑定原人员记录（接管角色、页面组合、Scope 与 Owner 关系）。切换后执行
    `sscc-auth purge-passwords` 删除全部密码哈希并写审计。不做按人逐步切换。
13. **没有 MFA 的风险（已接受）。** 过渡期 Production 只有单一密码因素。补偿控制：5 次失败锁定 15 分钟（按账号与来源）、
    8 小时会话、全程审计、只允许内网 / 网关访问、明文不落库不入日志。Production 启用 `password` 模式前须 Security Admin 在
    threat-model 中签字确认；Entra 就绪即按 D12 切换。
14. **管理员保护规则。** 管理员不能停用自己；系统中至少保留一个启用中的 Dashboard Admin（停用或撤销最后一个时拒绝）；
    管理员不能在门户重置自己的密码，只能用「修改密码」（需当前密码）。管理员可以重置其他管理员的密码。
15. **其他沿用。** 门户仍只对 Dashboard Admin 开放；只是 Application Owner 的人同样可以开通密码；登录卡片「测试环境」标签只在
    `SSCC_ENVIRONMENT ∈ {dev, test}` 时显示；所有门户写操作带 `row_version`、请求 ID 与审计，审计与日志中从不出现密码。

## Consequences

* 后端：`AuthMode.PASSWORD`、新表 `local_credentials`、`people` 增加 `disabled_at` / `disabled_by` / `row_version`；
  `POST /api/auth/login` 增加首次改密一步、`POST /api/auth/password`；门户新增重置密码、修改账号、停用 / 启用接口；
  `sscc-auth set-password` / `purge-passwords`；Entra 绑定改为按 `people.email`。细节见 Spec 0013。
* 前端：登录卡片「设置新密码」一步与新提示；侧栏「修改密码」；权限门户的账号区（邮箱、姓名、状态、密码状态、最近登录）、
  一次性密码框、添加用户带初始密码。
* 运维：现有 `.env` 中的 `SSCC_AUTH_MODE=local_test` 与 `SSCC_TEST_ACCOUNTS` 需改为 `password` 并用 CLI 为 niki.li 设置密码。
* 文档：PRD §2.3 / §4 / §8.3 / §11 / §12、CONTEXT.md、threat-model（新增 §2.8）、rbac-matrix、field-dictionary、design-system、UAT 脚本同步。
* 风险：SSCC 在过渡期成为凭据存储方；用户可能沿用企业域密码（登录卡片与修改密码对话框不加说明文字，由管理员交付初始密码时提醒）；
  没有 MFA（D13）。Entra 就绪后这些风险随 D12 消除。
