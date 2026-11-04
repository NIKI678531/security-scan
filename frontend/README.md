# SSCC web application

React front end for the **Security Scan Control Center (SSCC)**: a light, dense workbench with five
top-level areas — Overview, Scan Runs, Findings, Applications, Reports & Audit — plus Finding and
Application drill-downs.

Stack: Vite 6 · React 18 · TypeScript (strict) · React Router 6 · TanStack Query 5 · optional MSAL (Entra ID).
Plain CSS with design tokens (`src/styles/tokens.css`); charts are hand-rolled SVG.

## Interface direction

The front end follows the OneTouch shallow-white system: a quiet `#fafafa` canvas, white work surfaces,
fine borders, restrained blue interaction states and a stable header/sidebar shell. Pages use the same
task order — context, filters, key facts, primary content and controlled actions — while keeping every
existing API, route, permission check and confirmation flow intact. At narrower widths, navigation becomes
a horizontally scrollable rail and dense grids reflow without hiding essential actions.

## Run locally

```bash
npm install
npm run dev          # http://localhost:5173, proxies /api and /health to http://localhost:8001
```

Start the FastAPI backend on port 8001 first (see `../backend`). To point the dev proxy elsewhere:

```bash
SSCC_API_URL=http://localhost:9000 npm run dev
```

| Script              | What it does                                  |
| ------------------- | --------------------------------------------- |
| `npm run dev`       | Vite dev server with API proxy                |
| `npm run typecheck` | `tsc --noEmit`                                |
| `npm run lint`      | ESLint (flat config; bans `dangerouslySetInnerHTML`) |
| `npm run test`      | Vitest + Testing Library                      |
| `npm run build`     | Type-check, then production build to `dist/`  |

## Authentication modes

The SPA reads `GET /api/config` (unauthenticated) at start-up and follows the backend's mode. No
identity settings are baked into the bundle.

- **`none`** (default locally): no login, redirect, token or persona selector. Requests are handled as
  an anonymous Security Admin so every application area and controlled action remains usable.
- **`dev`** (dev/test only — the backend refuses it in UAT and Production): the top bar shows a
  persona switcher. Each request carries `X-SSCC-Dev-User: <persona key>`; the choice is kept in
  `localStorage` (`sscc.devPersona`). Switching persona clears all cached data.
- **`entra`**: MSAL redirect sign-in against `entra_tenant_id` / `entra_client_id`, then
  `acquireTokenSilent` for `entra_api_scope`; requests carry `Authorization: Bearer <token>`.
  MSAL is code-split and only downloaded in this mode. Tokens are cached in `sessionStorage`.

The UI hides actions using `permissions`, `allowed_transitions` and `can_*` flags returned by the API,
but **every rule is enforced server-side**; the UI never grants anything.

## Conventions

- **API contract** — `src/api/types.ts` mirrors `backend/sscc/schemas.py` field-for-field. Change both together.
- **Time** — the API returns UTC ISO strings; the UI always renders Asia/Hong_Kong (`HKT`).
- **Filters live in the URL** — every list is shareable; Findings also supports saved personal views.
  A bare `/findings` opens the default view `assignee=me&open_only=true`.
- **Optimistic concurrency** — writes send `row_version`; on HTTP 409 the page reloads the record and
  says so.
- **Severity / status** — never colour alone: each priority is colour + glyph + label
  (Critical ◆, High ▲, Medium ●, Low ○, Info ·). Business priority leads; scanner severity is shown
  beside it and never edited.
- **Data quality** — a run with `missing_artifact`, `unsupported_schema`, `partial_import` or
  `failed` is shown as “Data quality failed — results not counted”, never as zero findings.
- **Controlled actions** — bulk actions are limited to assign, set priority and request retest.
  Retest, exceptions, invalidation, closure and approvals each use an explicit form with a
  confirmation step (`confirm: true`).
- **Untrusted text** — scanner output is rendered as text only; links are limited to http(s) and open
  with `rel="noopener noreferrer"`; no third-party scripts or fonts are loaded.
- **Charts** — palette from the dataviz reference (validated for CVD on `#ffffff`); every chart has a
  table view, legend, keyboard-readable crosshair and selective direct labels.

## Source layout

```
src/
  api/          client (fetch + auth headers), React Query hooks, contract types
  auth/         AuthProvider (anonymous/dev), EntraAuth (optional MSAL, lazy), context
  components/   layout, badges, dialogs, controls, person picker, charts/
  lib/          formatting (HKT), vocabulary, URL filters, access hints, links
  pages/        Overview, ScanRuns(+Detail), Findings, FindingDetail (+finding/ dialogs),
                Applications(+Detail), Reports & Audit
  styles/       tokens, base, components, pages
  test/         Vitest specs
```
