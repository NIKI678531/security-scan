# ADR 0026 — 登录页、CSOP 企业账号与测试账号

* Status: Accepted（2026-11-20，随 [Spec 0012](../specs/0012-sign-in-and-access-onboarding.md) 批准；同日第六轮评审按
  ResearchFlow 登录页修订 D2、D3、D5、D7、D10，新增 D11）。D3 的测试账号白名单与「UAT / Production 拒绝」、D4 的 `.env` 引导管理员、
  D11 的「不做修改密码」由 [ADR 0029](0029-admin-managed-password-sign-in.md)（Accepted，2026-11-23）取代；其余各条继续有效
* Related: [ADR 0010](0010-local-single-node-mode.md)、[ADR 0022](0022-v2-page-boundaries-and-access.md)、
  [ADR 0024](0024-v2-ui-redesign-zh-default-and-owner-first.md) D15、[ADR 0027](0027-owner-access-to-reports-and-audit.md)、
  [Spec 0010](../specs/0010-v2-functional-scope-and-page-access.md)、[PRD §2.3](../PRD.md)、[threat-model.md](../threat-model.md)
* Supersedes: 无。细化 PRD §2.3「通过公司 SSO 读取企业账号」与页面设计说明 §3.2「Signed out」低保真布局；
  ADR 0010 的本地免登录模式（`SSCC_AUTH_MODE=none`）保持不变，本 ADR 新增一种只用于测试的登录模式。
* 原型：[docs/design/prototype/index.html](../design/prototype/index.html)（`#login`）

## Context

* v2 只写了「公司 SSO 登录按钮」，没有登录页设计；本地模式免登录，测试同事无法以真实身份体验角色、导航与审计。
* 使用者全部是 CSOP 员工，账号为 `@csopasset.com` 企业账号，由 CSOP 统一身份平台管理（Microsoft 365 / Entra ID 租户）。
* 评审要求（2026-11-20）：登录页参考 csop-ai/ResearchFlow 的登录设置；测试阶段先用一个测试账号 `niki.li@csopasset.com` 登录；
  之后由权限门户逐步开放其他人的权限。
* 第六轮评审提供了 ResearchFlow 源码（`frontend/src/pages/Auth.jsx`、`components/LoginCard`、`backend/app/routers/auth.py`、
  `utils/microsoft_auth.py`、《用户使用手册》§3–§4）。它的登录设置是：全屏动态背景上居中一张白色卡片；卡片头为 Logo │ 产品名与
  「欢迎回来，请登录您的账号」；字段「用户名 / 邮箱」与「密码」；错误提示在按钮上方；按钮提交中显示「登录中...」；分隔线下是
  「使用 Microsoft 账号登录」（当前禁用）；底部「还没有账号？立即注册」。后端：失败提示「登录失败，请检查用户名/邮箱和密码」，
  同一标识连续 5 次失败锁定 15 分钟（429）；未激活账号返回「账号未激活，请等待管理员审核」（403）；Microsoft 登录走租户 OIDC +
  PKCE 并校验 `tid`；登录写 `USER_LOGIN` 日志。

## Decision

1. **所有页面都需要登录。** 未登录访问任何地址都进入 `/login`，登录成功后回到原地址；会话过期同样回到 `/login` 并提示「登录已过期」。
2. **只接受 `@csopasset.com` 企业账号。** 字段沿用 ResearchFlow 的「用户名 / 邮箱」：可输入 `名字.姓氏` 或完整邮箱（不区分大小写），
   占位提示「名字.姓氏@csopasset.com」；其他域名在校验密码之前即被拒绝（「只支持 @csopasset.com 企业账号」）。生产环境另由
   Entra 租户 ID（`tid`）与令牌中的 UPN 域名双重校验。（第六轮取代：账号框固定显示 `@csopasset.com` 后缀。）
3. **按环境分两种登录方式，同一个登录页。**
   * 测试阶段：新增 `SSCC_AUTH_MODE=local_test`。卡片显示「测试环境」标签、用户名 / 邮箱与密码，只接受配置中的测试账号白名单。
     测试账号的密码以 argon2id 哈希保存在 `.env` / Key Vault，仓库中不出现明文或哈希；`local_test` 与 `dev` 一样在 UAT / Production
     启动时被拒绝。原型为演示使用加盐 SHA-256 比对，不代表实现方式。
   * 目标（UAT / Production）：CSOP 统一身份平台（Entra ID，OIDC 授权码 + PKCE，前端 MSAL）。与 ResearchFlow 相同，卡片中
     分隔线下的「使用 Microsoft 账号登录」按钮在 Entra 配置完成前禁用并标「即将开放」；启用后它是唯一入口，密码框隐藏，
     SSCC 不接收、不保存企业密码。（第六轮取代：只有账号框 +「使用 CSOP 账号登录」。）
4. **首个测试账号：`niki.li@csopasset.com`，平台管理员（Dashboard Admin），四个业务页面 + 权限门户，全部 Application。**
   它是测试环境的引导管理员；其他人的访问由它在权限门户开通。
5. **登录只证明身份，权限来自权限门户。** 角色、页面组合与 Application Scope 仍按 ADR 0022 / 0027 / Spec 0010 由服务端计算。
   与 ResearchFlow 的「账号未激活」相同，身份有效但没有任何授权的账号不建立会话，登录页提示
   「账号尚未开通 SSCC 访问权限，请联系平台管理员在权限门户开通。」（403）。（第六轮取代：登录后显示「尚未开通」页面。）
6. **开放更多权限的路径：** SSCC 没有自助注册、邀请码或邮箱验证码（ResearchFlow 有）。平台管理员在权限门户「添加用户」
   （输入 `@csopasset.com` 账号，姓名可自动生成），新用户为「未分配角色」；再勾选角色、页面组合与 Application Scope，预览后应用。
   全部写审计。生产环境中该记录在用户首次 SSO 登录时与 Entra `oid` 绑定。登录卡片底部以「还没有访问权限？请联系平台管理员在
   权限门户开通。」代替 ResearchFlow 的「还没有账号？立即注册」。
7. **防暴力尝试（按 ResearchFlow）：** 未知账号与错误密码使用同一提示「登录失败，请检查用户名/邮箱和密码。」；同一标识连续 5 次失败
   锁定 15 分钟（429，提示剩余分钟数，按钮禁用）；SSCC 另在第 3 次失败起提示剩余次数，并对同一来源计数。（第六轮取代：暂停 60 秒。）
8. **会话：** 绝对时长 8 小时；退出登录立即失效，浏览器后退不显示业务数据；会话只保存账号、姓名与角色，不保存密码或令牌明文。
   与 ResearchFlow 把 access / refresh token 存在 `localStorage` 不同，SSCC 使用 `HttpOnly; Secure; SameSite=Lax` 会话 Cookie。
9. **审计：** 登录成功、登录失败、锁定、退出、会话过期、添加用户写入 `audit_events`（只追加），事件类型「登录与权限」；
   记录账号与来源的带密钥哈希，从不记录密码。
10. **登录页视觉（按 ResearchFlow 的结构，用 SSCC 的设计系统）。** 全屏 `--brand-strong` 背景，铺满 SSCC 四种严重度图形
    （八边形、三角、圆、方块）组成的图形场，取代 ResearchFlow 的 Prism 动画：加载时卡片周围一圈图形以涟漪方式一次性变为对勾——
    「从问题到修复」；只用品牌色调、不用严重度色、`aria-hidden`，`prefers-reduced-motion` 时直接显示终态，≤ 719px 隐藏。
    居中白色卡片（最宽 450px，`--radius-lg`，`--shadow-pop`）：右上角「测试环境」标签；头部 SSCC 标识 │「SSCC」与欢迎语
    「欢迎回来，请使用 CSOP 企业账号登录」；用户名 / 邮箱、密码（含显示 / 隐藏）、提示区（错误、锁定、已退出、已过期）、
    「登录」主按钮（提交中「登录中…」）、「或」分隔线、Microsoft 按钮、开通权限指引。页面右上角为语言切换，底部为机构名。
    欢迎语是入口页的引导，不属于业务页面「不加副标题」的约束范围。Microsoft 标识在禁用状态用单色；启用时使用 Microsoft 官方按钮素材。
    新增 token：`--on-brand`、`--on-brand-2`、`--on-brand-line`、`--on-brand-fill`；品牌蓝的使用范围在 ADR 0024 D15（侧栏、标题）
    之外增加登录页背景。侧栏底部显示当前登录人与「退出登录」。（第六轮取代：左右两栏品牌面板 + 主张句与 `--fs-hero`。）
11. **不照搬的部分：** 自助注册、邀请码、邮箱验证码、找回密码、设备指纹与刷新令牌都不进入 SSCC；ResearchFlow 的反爬虫
    （工作量证明、重放保护）不在本期范围，由网关与速率限制替代。

## Consequences

* 后端：`AuthMode.LOCAL_TEST`、`POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/config`、会话签发与校验、失败计数
  （15 分钟锁定）、`auth.*` 审计事件；配置校验在 UAT / Production 拒绝 `local_test`；新增生成 argon2id 哈希的 CLI。细节见 Spec 0012。
* 前端：`/login` 路由、全局登录守卫与回跳、侧栏身份区；Entra 上线时启用卡片中的 Microsoft 按钮并隐藏密码框，不另做页面。
* 权限门户增加「添加用户」与「未分配角色」状态；Spec 0010 工单 7 的范围随之扩大。
* PRD §2.3、§4 身份行与 §9 安全行、threat-model（凭据撞库、测试账号遗留启用、会话固定）、CONTEXT.md、UAT 脚本需同步（Spec 0012 批准后）。
* 风险：评审给出的测试密码为 7 位纯数字，只适合本机测试；进入任何共享环境前必须更换为强密码或直接改用 Entra（Spec 0012 未决项）。
