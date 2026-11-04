import { useEffect, useId, useState, type KeyboardEvent } from "react";

import { usePeople } from "../api/hooks";
import type { PersonOut } from "../api/types";

/** Accessible combobox over /api/people (scoped to the application when known). */
export function PersonPicker({
  applicationId,
  value,
  onChange,
  autoFocus,
  label = "Assignee",
}: {
  applicationId?: string | null;
  value: PersonOut | null;
  onChange: (person: PersonOut | null) => void;
  autoFocus?: boolean;
  label?: string;
}) {
  const [query, setQuery] = useState(value?.name ?? "");
  const [debounced, setDebounced] = useState(query);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const inputId = useId();

  useEffect(() => {
    const handle = window.setTimeout(() => setDebounced(query.trim()), 250);
    return () => window.clearTimeout(handle);
  }, [query]);

  const people = usePeople(debounced, applicationId);
  const options = people.data ?? [];

  const choose = (person: PersonOut) => {
    onChange(person);
    setQuery(person.name);
    setOpen(false);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setActive((i) => Math.min(options.length - 1, i + 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(0, i - 1));
    } else if (event.key === "Enter" && open) {
      event.preventDefault();
      const person = options[active];
      if (person) choose(person);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div className="field picker">
      <label htmlFor={inputId} className="req">
        {label}
      </label>
      <input
        id={inputId}
        className="input"
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && options[active] ? `${listId}-${active}` : undefined}
        autoComplete="off"
        autoFocus={autoFocus}
        placeholder="Search people by name or email"
        value={query}
        maxLength={120}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          setActive(0);
          if (value) onChange(null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onKeyDown={onKeyDown}
      />
      {open && (
        <div className="popover" role="listbox" id={listId} aria-label="People">
          {people.isPending && <div className="option muted">Searching…</div>}
          {!people.isPending && options.length === 0 && <div className="option muted">No matching people</div>}
          {options.map((person, index) => (
            <div
              key={person.oid}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={value?.oid === person.oid}
              data-active={index === active}
              className="option"
              onMouseDown={(e) => {
                e.preventDefault();
                choose(person);
              }}
              onMouseEnter={() => setActive(index)}
            >
              <span>{person.name}</span>
              {person.email && <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>{person.email}</span>}
            </div>
          ))}
        </div>
      )}
      {value && <div className="field__hint">Selected: {value.name}</div>}
    </div>
  );
}
