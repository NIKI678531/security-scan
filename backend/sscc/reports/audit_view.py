"""Audit view (Spec 0011 §Reports & Audit · 审计视图; ADR 0027 for Application Owners).

Six event types; ingestion outcomes are Run records and never appear here. Application Owners see events on
their own Applications and events they performed themselves - nothing else.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sscc.domain import AUDIT_VIEW_CATEGORIES, Role
from sscc.identity.principal import Principal
from sscc.models import Application, AuditEvent
from sscc.timeutil import HKT, utcnow

ROLE_LABEL = {
    "zh-CN": {
        "dashboard_admin": "平台管理员",
        "it_head": "IT 主管",
        "security_admin": "安全管理员",
        "application_owner": "应用负责人",
        "system": "系统服务",
        "none": "未登录",
    },
    "en": {
        "dashboard_admin": "Dashboard Admin",
        "it_head": "IT Head",
        "security_admin": "Security Admin",
        "application_owner": "Application Owner",
        "system": "System service",
        "none": "Signed out",
    },
}

SUMMARY: dict[str, dict[str, str]] = {
    "zh-CN": {
        "auth.signed_in": "登录 SSCC",
        "auth.sign_in_failed": "登录失败",
        "auth.locked": "连续 {n} 次登录失败，账号锁定 {m} 分钟",
        "auth.signed_out": "退出登录",
        "auth.session_expired": "登录过期，自动退出",
        "auth.access_denied": "账号尚未开通 SSCC 访问权限，拒绝登录",
        "access.user_added": "添加用户 {email}（未分配角色）",
        "access.changed": "更新 {name} 的角色、页面与应用范围",
        "me.role_switched": "切换查看身份为{role}",
        "application.owners_changed": "更新 {app} 的负责人：{names}",
        "application.updated": "更新应用配置：{app}",
        "application.onboarding_completed": "{app} 完成扫描接入",
        "application.onboarding_reopened": "{app} 撤销扫描接入",
        "application.registered": "登记应用 {app}",
        "application.registry_updated": "更新应用登记 {app}",
        "application.sla_policy_changed": "调整 {app} 的 SLA：{days}；原因：{reason}",
        "finding.priority_changed": "把 {key} 的优先级调整为 {p}",
        "finding.work_updated": "更新 {key} 的处理字段",
        "package.generated": "生成 {app} 的整改包（{n} 个问题）",
        "package.downloaded": "下载 {app} 的整改包（{n} 个问题）",
        "export.findings": "导出当前问题列表（{n} 行）",
        "export.report": "导出周期报告（{fmt}）",
        "notification.sent": "发送提醒：{subject}",
        "notification.failed": "提醒发送失败：{subject}",
        "scan_run.replay_requested": "重放 {run} 的报告处理",
        "scan_run.replayed": "完成 {run} 的重放",
        "security_gate.decided": "记录 {run} 的安全门禁决定（{decision}）",
    },
    "en": {
        "auth.signed_in": "Signed in to SSCC",
        "auth.sign_in_failed": "Sign-in failed",
        "auth.locked": "{n} failed sign-ins; account locked for {m} min",
        "auth.signed_out": "Signed out",
        "auth.session_expired": "Session expired; signed out",
        "auth.access_denied": "Account has no SSCC access; sign-in refused",
        "access.user_added": "Added user {email} (no role)",
        "access.changed": "Updated roles, pages and Application scope for {name}",
        "me.role_switched": "Switched active role to {role}",
        "application.owners_changed": "Changed Application Owners for {app}: {names}",
        "application.updated": "Updated application configuration: {app}",
        "application.onboarding_completed": "{app} completed scan onboarding",
        "application.onboarding_reopened": "{app} scan onboarding reopened",
        "application.registered": "Registered application {app}",
        "application.registry_updated": "Updated application registry entry {app}",
        "application.sla_policy_changed": "Changed SLA for {app}: {days}; reason: {reason}",
        "finding.priority_changed": "Set priority of {key} to {p}",
        "finding.work_updated": "Updated planning fields for {key}",
        "package.generated": "Generated remediation package for {app} ({n} Findings)",
        "package.downloaded": "Downloaded remediation package for {app} ({n} Findings)",
        "export.findings": "Exported current Findings result ({n} rows)",
        "export.report": "Exported periodic report ({fmt})",
        "notification.sent": "Sent reminder: {subject}",
        "notification.failed": "Reminder failed: {subject}",
        "scan_run.replay_requested": "Replayed report processing for {run}",
        "scan_run.replayed": "Replay of {run} completed",
        "security_gate.decided": "Recorded security gate decision for {run} ({decision})",
    },
}

SEV_SHORT = {"zh-CN": ("严重", "高危", "中危", "低危"), "en": ("Critical", "High", "Medium", "Low")}


def _days_text(lang: str, after: dict[str, Any]) -> str:
    days = after.get("days") or {}
    labels = SEV_SHORT[lang]
    unit = " 个工作日" if lang == "zh-CN" else " working days"
    parts = [f"{labels[i]} {days.get(s, '—')}" for i, s in enumerate(("critical", "high", "medium", "low"))]
    start = after.get("clock_start")
    clock = (f" · {start} 起算" if lang == "zh-CN" else f" · clock from {start}") if start else ""
    return " / ".join(parts) + unit + clock


def _finding_key(event: AuditEvent) -> str:
    key = (event.details or {}).get("finding")
    if key:
        return str(key)
    target = event.target_id or ""
    return f"F-{int(target):06d}" if target.isdigit() else target


def summary(event: AuditEvent, lang: str, app_names: dict[str, str]) -> str:
    template = SUMMARY[lang].get(event.action)
    d = event.details or {}
    app = app_names.get(event.application_id or "", event.application_id or "")
    values: dict[str, Any] = {
        "app": d.get("application") or app,
        "n": len(d.get("findings", []))
        if isinstance(d.get("findings"), list)
        else d.get("findings", d.get("rows", "")),
        "m": d.get("minutes", 15),
        "names": ("、" if lang == "zh-CN" else ", ").join(d.get("after_names", [])),
        "email": d.get("email", ""),
        "name": d.get("name", ""),
        "role": ROLE_LABEL[lang].get(str(d.get("to")), str(d.get("to", ""))),
        "days": _days_text(lang, d.get("after") or {})
        if event.action == "application.sla_policy_changed"
        else "",
        "reason": d.get("reason", ""),
        "key": _finding_key(event),
        "p": ((d.get("changes") or {}).get("business_priority") or {}).get("after") or "—",
        "fmt": str(d.get("format", "")).upper(),
        "subject": d.get("subject", ""),
        "run": d.get("run", event.target_id),
        "decision": d.get("decision", ""),
    }
    if event.action == "auth.locked":
        values["n"] = d.get("failures", 5)
    if template is None:
        return event.action
    try:
        return template.format(**values)
    except (KeyError, ValueError):
        return template


def visible_events_query(principal: Principal, since: datetime) -> Any:
    stmt = select(AuditEvent).where(
        AuditEvent.created_at >= since, AuditEvent.category.in_(AUDIT_VIEW_CATEGORIES)
    )
    if principal.active_role == Role.APPLICATION_OWNER:
        stmt = stmt.where(
            or_(AuditEvent.application_id.in_(sorted(principal.scope)), AuditEvent.actor_oid == principal.oid)
        )
    elif not principal.scope_all:
        stmt = stmt.where(
            or_(AuditEvent.application_id.in_(sorted(principal.scope)), AuditEvent.application_id.is_(None))
        )
    return stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())


def audit_view(
    session: Session,
    principal: Principal,
    *,
    days: int,
    actor: str | None,
    category: str | None,
    q: str,
    application_id: str | None,
    limit: int,
    lang: str,
    today: date,
) -> dict[str, Any]:
    since = datetime.combine(today - timedelta(days=days - 1), time(0, 0), tzinfo=HKT)
    events = list(session.scalars(visible_events_query(principal, since)))
    app_names = dict(session.execute(select(Application.id, Application.name)).all())
    actors = sorted({(e.actor_oid, e.actor_name) for e in events}, key=lambda x: x[1].lower())
    filtered = []
    needle = q.strip().lower()
    for e in events:
        if actor and e.actor_oid != actor:
            continue
        if category and e.category != category:
            continue
        if application_id and e.application_id != application_id:
            continue
        text = summary(e, lang, app_names)
        if needle and needle not in f"{text} {e.key} {e.actor_name} {e.target_id or ''}".lower():
            continue
        filtered.append((e, text))
    by_day: dict[date, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    by_cat: dict[str, int] = defaultdict(int)
    for e, _ in filtered:
        d = e.created_at.astimezone(HKT).date()
        by_day[d][e.category] += 1
        by_cat[e.category] += 1
    day_rows = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        cats = dict(by_day.get(d, {}))
        day_rows.append({"date": d.isoformat(), "total": sum(cats.values()), "by_category": cats})
    return {
        "total": len(filtered),
        "items": [
            {
                "id": e.id,
                "key": e.key,
                "at": e.created_at,
                "actor": {"oid": e.actor_oid, "name": e.actor_name, "role": e.actor_role or "none"},
                "role_label": ROLE_LABEL[lang].get(e.actor_role or "none", e.actor_role or ""),
                "category": e.category,
                "action": e.action,
                "summary": text,
                "application": {
                    "id": e.application_id,
                    "name": app_names.get(e.application_id, e.application_id),
                }
                if e.application_id
                else None,
                "target": {"type": e.target_type, "id": e.target_id},
                "request_id": e.request_id,
            }
            for e, text in filtered[:limit]
        ],
        "actors": [{"oid": oid, "name": name} for oid, name in actors],
        "by_day": day_rows,
        "by_category": dict(by_cat),
        "days": days,
        "data_updated_at": utcnow(),
    }
