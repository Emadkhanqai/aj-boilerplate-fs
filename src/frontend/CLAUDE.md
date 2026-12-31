# CLAUDE.md — frontend

Conventions for `src/frontend`. Read this and `DESIGN.md` before writing any UI.

## Stack

Angular 21 · Nx monorepo · PrimeNG 21 · TanStack Query · Vitest · Playwright · MSW.

## Layout

```
apps/
  web/          the application: bootstrap, routes, design CSS, MSW mocks, public pages (login, signing out, access denied)
  web-e2e/      Playwright journeys + the axe-core accessibility gate
libs/
  auth/                    gateway/dev providers, guards, role -> capability map. NO tokens.
  data-access/api-types/   GENERATED from OpenAPI. Never hand-edited.
  data-access/api-client/  the only place that talks HTTP
  shared/ui/               presentational components, no feature knowledge
  shared/util/             formatters and helpers, no UI, no HTTP
  shell/                   sidebar, top bar, layout, nav config
  feature-items/           SAMPLE FEATURE — read it, copy it, delete it
  feature-admin/           Users & roles and Sign-in history (canAdminister); API: AdminApiService
```

**Import direction is enforced, not advisory:** `app → feature → shared`. `shared/*` never imports
a feature; features never import each other. The rule lives in `@nx/enforce-module-boundaries`
(`eslint.config.mjs`) and lint fails if you break it. If two features need the same thing, it
moves to `shared/*` — it does not get imported sideways.

## Non-negotiables

1. **Standalone components, signals, `OnPush`, `inject()`.** No NgModules. No constructor
   injection. No `ChangeDetectionStrategy.Default`.
2. **Strict TypeScript. No `any`, ever** — not in tests, not "temporarily". Use `unknown` and
   narrow it.
3. **PrimeNG only.** No bare `<button>`, `<input>`, `<select>`, `<textarea>`, or hand-rolled
   `<table>` in a template. Dropdowns are searchable and A–Z sorted (`sortByLabel`) by default.
   *One documented exception:* `libs/shared/ui/src/lib/whats-new-modal` — a bespoke "What's new"
   spotlight with its own markup, literal colours, and keyframe animations. It is a one-off
   marketing surface that must not look like the rest of the app and has no PrimeNG equivalent;
   the exception is scoped to that component, is explained in its class comment, and does not
   extend to accessibility (it carries its own `role="dialog"`/`aria-*` wiring). Do not cite it
   as precedent for anything else.
4. **API types are generated.** `npm run generate:api` reads `docs/api/openapi.json` and writes
   `libs/data-access/api-types/src/lib/generated.ts`. Never hand-edit it, and never re-declare a
   backend DTO anywhere else. If you need a shape the API does not expose, change the API.
   (`types.ts` beside it is hand-written on purpose: the generated shapes are all optional and lose
   the `status` union, so the sample `Item` types and the `ApiResponse<T>` envelope live there until
   the OpenAPI document declares required properties and enums.)
5. **Versioned endpoints only** — `/api/v1/...`.
6. **The `ApiResponse<T>` envelope is unwrapped centrally** by `envelopeInterceptor`. Feature code
   never touches `.data`. A `success: false` body becomes a thrown `ApiError` whatever the HTTP
   status.
7. **Every data view handles loading, error, empty, and success.** All four. See
   `libs/feature-items/src/lib/item-list-page/item-list-page.html`.
8. **Role-aware UI is never a security boundary.** Capability checks (`auth.capabilities()`) hide
   things for clarity; the backend authorizes every request independently. Never implement a
   permission by hiding a button.
9. **No `innerHTML` with user content.** Angular escapes interpolation by default — keep it that
   way. `[innerHTML]`/`bypassSecurityTrust*` need an explicit review comment justifying them.
10. **Components ≤ 300 lines.** Past that, split: a container that fetches and a presentational
    child, or extract pure logic into a `*-support.ts` file that can be unit-tested directly.
11. **The browser holds no token.** Never store one in `localStorage`/`sessionStorage`, never attach an
    `Authorization` header from the SPA (nginx overwrites it anyway), never add a browser-side OIDC
    client. Sign-in is a full-page navigation to `/auth/login`; see `docs/auth/gateway-contract.md`.
    The SPA learns the user only from `GET /api/v1/me`.
12. **Only a 401 becomes a login redirect.** A 403 is a verdict and a 503/"access check unavailable"
    is an outage; neither starts a sign-in. `403` with `X-Usp-Access: revoked` opens the
    access-revoked dialog, whose only action is to sign out.
13. **No secrets in the repo.** `src/environments/*` and `public/env.js` hold placeholders only. The
    one runtime setting the SPA reads is `AUTH_MODE` (`gateway` | `dev`), written to `env.js` at
    container start by `docker/40-env.sh`. `AUTH_PROVIDER` is read by nginx, not the browser.

## Bundle budgets

Three budgets in `apps/web/project.json`. That file is schema-validated JSON and cannot carry
comments, so the reasoning lives here — change one, change this.

| Budget | Warn / error | Measured today | Catches |
|---|---|---|---|
| `initial` | 1.2mb / 1.6mb | **971.34 kB** | A feature imported eagerly that should have been lazy |
| `anyScript` | 900kb / 1.2mb | **744.35 kB** (largest chunk) | A single chunk ballooning — **including lazy ones**, which `initial` cannot see |
| `anyComponentStyle` | 10kb / 14kb | ~8 kB (the What's New modal) | A component carrying too much bespoke CSS — see ADR-0007 |

The `initial` and largest-chunk figures rose by about 85 kB and 77 kB when the two blocking
dialogs (access changed / access removed) moved into the root component: PrimeNG's `Dialog` is now
in the initial chunk instead of a lazy one. Budgets were left alone; the warning is still ~24% away.

Two things worth knowing before you touch these numbers:

- **The units are decimal.** `1kb` is 1000 bytes, not 1024. Verified, not assumed: an 880kb
  ceiling reports *"Budget 880.00 kB was not met by 6.85 kB with a total of 886.85 kB"*, which only
  reconciles at 1000. Getting this wrong overstates your headroom by about 2.4%.
- **Headroom is deliberate**, and each warning sits ~35% above what is measured today. ADR-0007
  records why: the `anyComponentStyle` budget was once set flush against the then-current size, and
  the very next legitimate addition tripped it by ten bytes. A ceiling set to hug today's size is a
  tripwire, not a budget. When one of these fires, the first question is what grew and why — not
  what number would make it stop.

## Optimistic concurrency

Any editable record carries a `rowVersion`. Read it with the record, send it back on update, and
when the server answers **409**, tell the user plainly that *someone else changed this* and offer
a reload. Never retry a rejected write silently — that is how one user's change erases another's.
`apiErrorMessage()` already produces the right copy; `item-form-page.ts` shows the whole pattern.

## State

- **Server state → TanStack Query.** Query keys include every parameter that changes the result
  (page, page size, search). Invalidate after mutations; do not hand-patch the cache unless you
  can explain why.
- **Local UI state → signals.** `signal`, `computed`, `effect` (sparingly — an `effect` that
  writes signals usually wants to be a `computed`).
- No global mutable stores.

## Commands

```sh
npm install

npx nx serve web                      # dev server; defaults to AUTH_MODE=dev (role picker), no proxy to an API
npm run dev:offline                   # same as `nx serve web --configuration=demo`: MSW-mocked API, no backend
docker compose up --build             # (repo root) the real thing: gateway, Auth service, Keycloak, API
npx nx build web                      # production build
npx nx run-many -t lint --all         # lint everything, incl. module boundaries
npx nx run-many -t test --all         # all unit tests
npx nx e2e web-e2e                    # Playwright journeys + axe (boots the demo build)
npm run generate:api                  # regenerate generated.ts from docs/api/openapi.json
```

## Definition of done

- `npx nx build web` succeeds with **no warnings**.
- `npx nx run-many -t lint --all` and `-t test --all` pass.
- Generated API types match the current OpenAPI document (regenerate, commit the diff).
- All four view states handled; keyboard-navigable; axe suite green.
- No `any`, no duplicated DTOs, no secrets.
- Every table column that holds data sorts, and every paginated list uses the standard paginator with a
  test of the rendered result ([`angular.md`](../../.claude/standards/angular.md)).
- A changed journey is shown working in a browser, by the steps a user takes.
- The full unit and Playwright suites pass in CI on the exact commit; locally you run the affected specs.
- **Nothing is pushed without explicit approval.**

## Adding a feature library

```sh
npx nx g @nx/angular:library --directory=libs/feature-<name> --standalone --prefix=app
```

Then: tag it `scope:feature-<name>` in `project.json`, add that tag to `eslint.config.mjs` (both
the `scope:app` allow-list and its own entry), add the path alias to `tsconfig.base.json`, add a
lazy route in `apps/web/src/app/app.routes.ts`, and add a nav entry in
`libs/shell/src/lib/nav-config.ts`. `libs/feature-items` is the worked example of all five.
