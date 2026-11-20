// 「集中问题 / 隐患」 summary (Spec 0011 round 5): one label column, a lead sentence and one row of cards / chips.
import { useState } from "react";
import { Link } from "react-router-dom";

import type { FindingsSummary } from "../../api/types";
import { Segments } from "../../components/Narrative";
import { Glyph } from "../../components/ui";
import { useI18n } from "../../i18n";

const VISIBLE = 10;

export function FindingsSummaryCard({
  data,
  activeQ,
  onCard,
  onJump,
}: {
  data: FindingsSummary | undefined;
  activeQ: string;
  onCard: (key: string) => void;
  onJump: (appId: string) => void;
}) {
  const { t, lang } = useI18n();
  const [all, setAll] = useState(false);
  if (!data) return <section className="card fsum" aria-busy="true" />;
  const conc = data.concentrated;
  const blind = data.blind_spots;
  const sep = lang === "zh-CN" ? "、" : ", ";
  const colon = lang === "zh-CN" ? "：" : ": ";
  const cards = all ? conc.cards : conc.cards.slice(0, VISIBLE);

  return (
    <section className="card fsum" aria-label={`${t("fs.conc")} · ${t("fs.blind")}`}>
      <div className="fsum__row">
        <div className="fsum__head">
          <span className="fsum__name">{t("fs.conc")}</span>
          <span className="fsum__num">{conc.to_do}</span>
          <span className="fsum__unit">{t("fs.concUnit")}</span>
        </div>
        <div className="fsum__main">
          <p className="fsum__lead">
            <Segments segments={conc.lead} />
          </p>
          {conc.cards.length ? (
            <div className={`ccards${all ? " is-wrap" : ""}`}>
              {cards.map((c) => {
                const meta = `${t("fs.cMeta", { a: c.applications, n: c.to_do })}${c.overdue ? ` · ${t("fs.cOd", { n: c.overdue })}` : ""}`;
                const tip = [c.name, c.key, meta, ...(c.fix ? [`${t("fs.fix")}${c.fix}`] : []), t("fs.tipApps", { apps: c.application_names.join(sep) })].join("\n");
                return (
                  <button key={c.key} className="ccard" type="button" aria-pressed={activeQ === c.key} data-tip={tip} onClick={() => onCard(c.key)}>
                    <span className="ccard__name">
                      <Glyph sev={c.severity} />
                      <span>{c.name}</span>
                    </span>
                    <span className="ccard__key">{c.key}</span>
                    <span className="ccard__meta">
                      {t("fs.cMeta", { a: c.applications, n: c.to_do })}
                      {c.overdue ? (
                        <>
                          {" · "}
                          <span className="od">{t("fs.cOd", { n: c.overdue })}</span>
                        </>
                      ) : null}
                    </span>
                    <span className="ccard__apps">{c.application_names.join(" · ")}</span>
                  </button>
                );
              })}
              {conc.cards.length > VISIBLE ? (
                <button className="ccard ccard--more" type="button" aria-expanded={all} onClick={() => setAll((v) => !v)}>
                  {all ? t("fs.less") : t("fs.more", { n: conc.cards.length - VISIBLE })}
                </button>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
      <div className="fsum__row">
        <div className="fsum__head">
          <span className="fsum__name">{t("fs.blind")}</span>
          <span className="fsum__num">{blind.total}</span>
          <span className="fsum__unit">{t("fs.blindUnit")}</span>
        </div>
        <div className="fsum__main">
          <p className="fsum__lead">
            <Segments segments={blind.lead} />
          </p>
          {blind.total ? (
            <div className="fsum__chips">
              {blind.not_onboarded.length ? (
                <span className="sgroup">
                  <span className="tag">
                    {t("fs.b.pending")} {blind.not_onboarded.length}
                  </span>
                  {blind.not_onboarded.map((a, i) => (
                    <span key={a.id} className="sgroup__item">
                      {i ? (
                        <span className="sgroup__sep" aria-hidden="true">
                          ·
                        </span>
                      ) : null}
                      <button className="link" type="button" data-tip={`${a.name}\n${t("f.owner")}${colon}${a.owners.join(", ")}`} onClick={() => onJump(a.id)}>
                        {a.name}
                      </button>
                    </span>
                  ))}
                </span>
              ) : null}
              {(["stale", "not_counted"] as const).map((key) =>
                blind[key].length ? (
                  <span className="sgroup" key={key}>
                    <span className={`tag${key === "not_counted" ? " tag--bad" : ""}`}>
                      {t(key === "stale" ? "fs.b.stale" : "fs.b.uncounted")} {blind[key].length}
                    </span>
                    {blind[key].map((x, i) => {
                      const label = `${x.application.name} · ${x.pipeline.toUpperCase()}`;
                      const tip = key === "stale" ? `${label}\n${t("fs.staleDays", { n: x.days ?? 0 })}` : `${label}\n${t(`an.k.${x.kind}`)}\n${x.reason}`;
                      return (
                        <span key={`${x.application.id}-${x.pipeline}`} className="sgroup__item">
                          {i ? (
                            <span className="sgroup__sep" aria-hidden="true">
                              ·
                            </span>
                          ) : null}
                          {x.run ? (
                            <Link to={`/findings/runs/${x.run.id}`} data-tip={tip}>
                              {label}
                            </Link>
                          ) : (
                            <span data-tip={tip} tabIndex={0}>
                              {label}
                            </span>
                          )}
                        </span>
                      );
                    })}
                  </span>
                ) : null,
              )}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
