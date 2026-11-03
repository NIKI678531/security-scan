import { useState } from "react";

import { useDecideException } from "../../api/hooks";
import type { ExceptionOut } from "../../api/types";
import { ConfirmCheck, FormDialog } from "../../components/Dialog";
import { useToast } from "../../components/toastContext";
import { fmtDate } from "../../lib/format";
import { EXCEPTION_LABEL } from "../../lib/vocab";

/** Approve / reject an exception request - explicit form with confirmation (plan 9.4, 12.7). */
export function DecisionDialog({ exception, onClose }: { exception: ExceptionOut; onClose: () => void }) {
  const decide = useDecideException();
  const toast = useToast();
  const [decision, setDecision] = useState<"approve" | "reject" | "">("");
  const [comment, setComment] = useState("");
  const [confirm, setConfirm] = useState(false);
  const label = EXCEPTION_LABEL[exception.type] ?? exception.type;
  return (
    <FormDialog
      open
      title={`Decide: ${label} for ${exception.finding_key}`}
      description={
        <>
          Requested by {exception.requested_by}
          {exception.expires_at ? ` · expires ${fmtDate(exception.expires_at)} HKT` : ""}
          {exception.duplicate_of_key ? ` · duplicate of ${exception.duplicate_of_key}` : ""}
        </>
      }
      onClose={() => {
        decide.reset();
        onClose();
      }}
      danger={decision === "reject"}
      onSubmit={() =>
        decision &&
        decide.mutate(
          { id: exception.id, body: { row_version: exception.row_version, decision, comment: comment.trim(), confirm: true } },
          {
            onSuccess: () => {
              toast(decision === "approve" ? "Approval recorded" : "Rejection recorded");
              onClose();
            },
          },
        )
      }
      submitLabel={decision === "reject" ? "Reject request" : "Approve request"}
      submitDisabled={!decision || !confirm || comment.trim().length < 3}
      busy={decide.isPending}
      error={decide.error}
    >
      <div className="field">
        <span className="field__label">Request reason</span>
        <div className="code-block" style={{ fontFamily: "var(--font-sans)", fontSize: "var(--fs-sm)" }}>
          {exception.reason}
        </div>
      </div>
      {exception.type === "risk_accepted" && (
        <div className="alert alert--info">
          <span className="alert__icon" aria-hidden="true">
            i
          </span>
          <div>
            Risk acceptance needs both Application Owner and Security/IT approval. Owner:{" "}
            <strong>{exception.owner_approved_by ?? "pending"}</strong> · Security/IT: <strong>{exception.security_approved_by ?? "pending"}</strong>
          </div>
        </div>
      )}
      <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="field__label req">Decision</legend>
        <div className="row" style={{ gap: 16, marginTop: 4 }}>
          <label className="checkbox">
            <input type="radio" name="decision" checked={decision === "approve"} onChange={() => setDecision("approve")} />
            Approve
          </label>
          <label className="checkbox">
            <input type="radio" name="decision" checked={decision === "reject"} onChange={() => setDecision("reject")} />
            Reject
          </label>
        </div>
      </fieldset>
      <div className="field">
        <label htmlFor="decision-comment" className="req">
          Comment
        </label>
        <textarea id="decision-comment" className="textarea" value={comment} maxLength={4000} onChange={(e) => setComment(e.target.value)} />
      </div>
      <ConfirmCheck checked={confirm} onChange={setConfirm}>
        I have reviewed the finding and its evidence. This decision is recorded in the audit log.
      </ConfirmCheck>
    </FormDialog>
  );
}
