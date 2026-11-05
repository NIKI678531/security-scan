import { useState } from "react";

import { useSetOwners } from "../api/hooks";
import type { OwnerOut, PersonOut } from "../api/types";
import { FormDialog } from "./Dialog";
import { PersonPicker } from "./PersonPicker";
import { OwnerTags } from "./Portfolio";
import { useToast } from "./toastContext";

export const MAX_OWNERS = 2;

export interface OwnedApplication {
  id: string;
  name: string;
  owners: OwnerOut[];
  owner_migration_required: boolean;
  row_version: number;
}

const sameOwners = (a: OwnerOut[], b: OwnerOut[]) => a.length === b.length && a.every((o, i) => o.oid === b[i]?.oid);

/** Security Admin owner editor: 1-2 people, explicit Save, optimistic lock (ADR 0014). */
export function OwnerEditor({ app }: { app: OwnedApplication }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="owner-editor__trigger" aria-label={`Edit owners for ${app.name}`} onClick={() => setOpen(true)}>
        <OwnerTags owners={app.owners} required={app.owner_migration_required} />
        <svg className="owner-editor__icon" viewBox="0 0 12 12" aria-hidden="true">
          <path d="M8.5 1.5l2 2L4 10H2V8z" />
        </svg>
      </button>
      {open && <OwnerDialog app={app} onClose={() => setOpen(false)} />}
    </>
  );
}

function OwnerDialog({ app, onClose }: { app: OwnedApplication; onClose: () => void }) {
  const [draft, setDraft] = useState<OwnerOut[]>(app.owners);
  const [pickerKey, setPickerKey] = useState(0);
  const setOwners = useSetOwners(app.id);
  const toast = useToast();

  const add = (person: PersonOut | null) => {
    if (!person || draft.length >= MAX_OWNERS || draft.some((o) => o.oid === person.oid)) return;
    setDraft([...draft, { oid: person.oid, name: person.name, email: person.email }]);
    setPickerKey((k) => k + 1);
  };
  const full = draft.length >= MAX_OWNERS;
  // A flagged application may be re-saved unchanged: that is the admin confirming the migrated owners.
  const unchanged = sameOwners(draft, app.owners) && !app.owner_migration_required;

  return (
    <FormDialog
      open
      title={`Owners · ${app.name}`}
      onClose={onClose}
      onSubmit={() =>
        setOwners.mutate(
          { row_version: app.row_version, owner_oids: draft.map((o) => o.oid) },
          {
            onSuccess: () => {
              toast("Owners updated");
              onClose();
            },
          },
        )
      }
      submitLabel="Save"
      submitDisabled={draft.length === 0 || unchanged}
      busy={setOwners.isPending}
      error={setOwners.error}
      conflictMessage="Application changed. Reload and retry."
    >
      <ul className="owner-editor__chips" aria-label="Selected owners">
        {draft.length === 0 && <li className="muted">No owners selected</li>}
        {draft.map((o) => (
          <li key={o.oid} className="owner-chip">
            <span>{o.name}</span>
            <button type="button" className="owner-chip__remove" aria-label={`Remove ${o.name}`} onClick={() => setDraft(draft.filter((d) => d.oid !== o.oid))}>
              ×
            </button>
          </li>
        ))}
      </ul>
      <div className="owner-editor__picker">
        <PersonPicker
          key={pickerKey}
          label="Add owner"
          value={null}
          onChange={add}
          disabled={full}
          hint={full ? `Max ${MAX_OWNERS} owners` : undefined}
          exclude={draft.map((o) => o.oid)}
          autoFocus={!full}
        />
      </div>
    </FormDialog>
  );
}
