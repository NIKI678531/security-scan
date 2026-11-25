// Stroke icon family from the prototype (docs/design/prototype/index.html). Decorative: aria-hidden.
// Paths are copied verbatim from the prototype so the product and the review prototype stay identical.

export type IconName =
  | "menu"
  | "shield"
  | "overview"
  | "findings"
  | "applications"
  | "reports"
  | "lock"
  | "chevron"
  | "back"
  | "down"
  | "download"
  | "info"
  | "warning"
  | "xcircle"
  | "clock"
  | "filex"
  | "check"
  | "close"
  | "file"
  | "folder"
  | "refresh"
  | "external"
  | "package"
  | "search"
  | "grid"
  | "line"
  | "bars"
  | "trend"
  | "target"
  | "layers"
  | "arrow"
  | "eyeoff"
  | "up"
  | "dn"
  | "plug"
  | "users"
  | "globe"
  | "pencil"
  | "eye"
  | "logout"
  | "userplus"
  | "key"
  | "copy"
  | "upload"
  | "plus"
  | "trash"
  | "more"
  | "prio";

const PATHS: Record<IconName, JSX.Element> = {
  "menu": <><path d="M4 7h16M4 12h16M4 17h16" /></>,
  "shield": <><path d="M12 3 4.5 6.2v5.2c0 4.1 3 7.4 7.5 9.1 4.5-1.7 7.5-5 7.5-9.1V6.2L12 3Z" /><path d="m9.2 12 1.8 1.8 3.9-4.1" /></>,
  "overview": <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  "findings": <><path d="M12 3 4 6.5v5c0 4.3 3.3 7.5 8 9.3 4.7-1.8 8-5 8-9.3v-5L12 3Z" /><path d="M12 8v5M12 16.5h.01" /></>,
  "applications": <><rect x="3" y="5" width="18" height="15" rx="2" /><path d="M8 5V3.5h8V5M3 10.5h18" /></>,
  "reports": <><path d="M6 3h9l4 4v14H6Z" /><path d="M15 3v4h4M9.5 12.5h6M9.5 16.5h6" /></>,
  "lock": <><rect x="4.5" y="10.5" width="15" height="10" rx="2" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" /></>,
  "chevron": <><path d="m9 18 6-6-6-6" /></>,
  "back": <><path d="m15 18-6-6 6-6" /></>,
  "down": <><path d="m6 9 6 6 6-6" /></>,
  "download": <><path d="M12 4v11m0 0 4-4m-4 4-4-4M5 19.5h14" /></>,
  "info": <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></>,
  "warning": <><path d="M12 3.5 2.8 20h18.4L12 3.5Z" /><path d="M12 10v4M12 17h.01" /></>,
  "xcircle": <><circle cx="12" cy="12" r="9" /><path d="m9 9 6 6M15 9l-6 6" /></>,
  "clock": <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  "filex": <><path d="M6 3h9l4 4v14H6Z" /><path d="M15 3v4h4M10 12l4 4M14 12l-4 4" /></>,
  "check": <><path d="m5 12.5 4.2 4.2L19 7" /></>,
  "close": <><path d="m6 6 12 12M18 6 6 18" /></>,
  "file": <><path d="M6 3h9l4 4v14H6Z" /><path d="M15 3v4h4" /></>,
  "folder": <><path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5Z" /></>,
  "refresh": <><path d="M20 11.5A8 8 0 1 0 18 17" /><path d="M20 5v6.5h-6.5" /></>,
  "external": <><path d="M14 4h6v6M10 14 20 4" /><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5" /></>,
  "package": <><path d="m12 3 8 4.2-8 4.2-8-4.2L12 3Z" /><path d="m4 7.2 8 4.2 8-4.2v9.6L12 21l-8-4.2V7.2Z" /><path d="M12 11.4V21" /></>,
  "search": <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4.2-4.2" /></>,
  "grid": <><rect x="4" y="4" width="7" height="7" rx="1" /><rect x="13" y="4" width="7" height="7" rx="1" /><rect x="4" y="13" width="7" height="7" rx="1" /><rect x="13" y="13" width="7" height="7" rx="1" /></>,
  "line": <><path d="M4 18 9.5 11l4 4L20 6" /><path d="M4 21h16" /></>,
  "bars": <><path d="M6 20V11M12 20V5M18 20v-6" /></>,
  "trend": <><path d="M3 17 9 11l4 4 8-8" /><path d="M15 7h6v6" /></>,
  "target": <><circle cx="12" cy="12" r="8.5" /><circle cx="12" cy="12" r="4.5" /><circle cx="12" cy="12" r=".8" /></>,
  "layers": <><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 13 9 5 9-5" /></>,
  "arrow": <><path d="M5 12h14M13 6l6 6-6 6" /></>,
  "eyeoff": <><path d="M3 3l18 18" /><path d="M10.6 5.1A10 10 0 0 1 12 5c5 0 8.5 4.5 9.5 7a14 14 0 0 1-2.6 3.6M6.6 6.6C4.4 8 3 10.2 2.5 12c1 2.5 4.5 7 9.5 7 1.7 0 3.2-.5 4.5-1.3" /><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" /></>,
  "up": <><path d="M12 19V5M6 11l6-6 6 6" /></>,
  "dn": <><path d="M12 5v14M6 13l6 6 6-6" /></>,
  "plug": <><path d="M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0V8ZM12 16v5" /></>,
  "users": <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6" /></>,
  "globe": <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" /></>,
  "pencil": <><path d="M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17v3Z" /><path d="m14 7 3 3" /></>,
  "eye": <><path d="M2.5 12C3.5 9.5 7 5 12 5s8.5 4.5 9.5 7c-1 2.5-4.5 7-9.5 7s-8.5-4.5-9.5-7Z" /><circle cx="12" cy="12" r="3" /></>,
  "upload": <><path d="M12 16V4m0 0-4 4m4-4 4 4M5 19.5h14" /></>,
  "plus": <><path d="M12 5v14M5 12h14" /></>,
  "trash": <><path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5" /></>,
  "more": <><circle cx="5.5" cy="12" r="1.2" /><circle cx="12" cy="12" r="1.2" /><circle cx="18.5" cy="12" r="1.2" /></>,
  "prio": <><path d="M7 4v16M3.5 16.5 7 20l3.5-3.5M17 20V4M13.5 7.5 17 4l3.5 3.5" /></>,
  "logout": <><path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4" /><path d="M10 16.5 5.5 12 10 7.5M5.5 12H15" /></>,
  "userplus": <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M19 8v6M16 11h6" /></>,
  "key": <><circle cx="7.5" cy="15.5" r="4" /><path d="m10.4 12.6 9.1-9.1M16 7l2.5 2.5M13.4 9.6l2 2" /></>,
  "copy": <><rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15V6a2 2 0 0 1 2-2h9" /></>,
};

export function Icon({ name }: { name: IconName }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PATHS[name]}
    </svg>
  );
}
