# MosAIQ Next - Codebase Guide (Root)

This document explains the code structure and logic by category so any engineer/agent can work safely and quickly.

## 1) Project Purpose

This is a Next.js App Router frontend for an LQA workflow with 4 stages:

1. `reviewer1`
2. `translator`
3. `reviewer2`
4. `arbitrator`

The central screen is the segment review workspace where each role:

- reads source/target text
- reviews up to 3 errors
- takes role-specific actions
- optionally edits target or comments
- submits segment/job decisions to role-specific endpoints

## 2) High-Level Architecture

Main layers:

- `src/app/*`: route entry points and layouts
- `src/components/*`: UI and view logic
- `src/hooks/*`: React Query wrappers for fetch/mutation
- `src/services/*`: API contracts + response normalization
- `src/types/index.ts`: shared domain types
- `src/lib/*`: axios client and cookie helpers
- `src/constants/*`: config + mock fallback data

Data flow:

1. Route loads page component.
2. Page renders feature component (for segment view: `SegmentViewer`).
3. `SegmentViewer` uses role-specific hooks to fetch segments.
4. Service maps snake_case API payloads to normalized camelCase objects.
5. UI local state tracks in-progress edits/actions.
6. On every action, mutation hook submits payload and invalidates query cache.
7. Refetch updates server-backed state in UI.

## 3) Routing and Layout Categories

### 3.1 Core App Shell

- `src/app/layout.tsx`: global HTML/body and providers
- `src/app/providers.tsx`: React Query client + Sonner toaster

### 3.2 Auth and Setup Pages

- `src/app/sign-in/page.tsx`
- `src/app/setup-password/page.tsx`
- `src/app/forgot-password/page.tsx`

### 3.3 Dashboard Area

- `src/app/dashboard/layout.tsx`: wraps content with top `NavBar`
- `src/app/dashboard/page.tsx`: dashboard entry
- `src/components/dashboard/*`: active jobs, completed jobs, notifications UI

### 3.4 LQA Segment Workspace

- `src/app/job/[rolename]/segment/[jobid]/page.tsx`
  - validates role against `RoleName`
  - parses `segment-order`
  - renders `SegmentViewer` in `Suspense`

## 4) Auth + Request Pipeline Category

### 4.1 Proxy and Route Protection

- `src/proxy.ts`:
  - rewrites `/api/*` to `API_BACKEND_URL` when configured
  - blocks private pages when `auth_access` cookie is absent
  - redirects authenticated users away from auth pages

### 4.2 Axios + Token Injection

- `src/lib/axios-config.ts`:
  - base URL from `API_BASE_URL`
  - JSON headers and timeout
  - request interceptor adds `Authorization: Bearer <token>` from cookies

### 4.3 Cookie Helpers

- `src/lib/cookie.ts`:
  - get/set/clear auth cookies
  - stores access/refresh/user info

## 5) Service Category (API Contracts)

Each service file owns one API domain and normalizes raw response format.

- `first-reviews-service.ts`
- `translations-service.ts`
- `reviewer2-service.ts`
- `arbitrator-service.ts`
- `submit-first-review-service.ts`
- `term-base-service.ts`
- `file-data-service.ts`
- dashboard-related services (`vendors`, `completed-jobs`, `notifications`)

Common pattern:

- define `Raw` API shape (snake_case)
- map to UI shape (camelCase)
- expose typed `get*`/`submit*` functions

## 6) Hook Category (React Query)

Fetch hooks:

- `useFirstReviews`, `useTranslations`, `useReviewer2`, `useArbitrator`
- plus dashboard and utility hooks (`useActiveJobs`, `useNotifications`, etc.)

Submit hooks:

- `useSubmitFirstReview`, `useSubmitTranslation`, `useSubmitReviewer2`, `useSubmitArbitrator`
- job submit variants (`useSubmit*Job`)

Mutation behavior:

- submits role-specific payload
- invalidates role query key (`["lqa", "..."]`)
- shows small success/error toasts

## 7) Segment Workspace Category (Core Logic)

Main file: `src/components/job-segment/segment-viewer.tsx`

Responsibilities:

- choose data source by role
- map API actions <-> role actions
- convert API segment fields into renderable `ErrorData[]`
- manage local state for:
  - error actions
  - edited errors
  - comments
  - added errors
  - edited target text
  - target resolution (`keep`/`update`)
  - track changes toggle
- submit full segment payload after each interaction
- compute completion gating rules
- handle segment navigation and keyboard shortcuts

### 7.1 Action Mapping Logic

Role action states are richer than API states.

UI role action examples:

- reviewer1: `accept`, `reject`, `edited`
- translator: `agree`, `disagree`
- reviewer2: `remove`, `keep`, `modify`
- arbitrator: `uphold`, `dismiss`, `revise`

API action values sent:

- `accept`, `reject`, `pending`, `edit`

Mapping functions:

- `apiActionToRoleAction(...)`
- `roleActionToApiAction(...)`

### 7.2 Target Resolution Logic

Target panel state is derived from:

- current error decisions
- dirty trigger rules by role
- resolution choice (`keep` or `update`)
- persisted `edited_target` from API

State outcomes:

- `clean`
- `dirty`
- `cancelled`
- `updated`

### 7.3 Completion Rules

Segment completion requires action coverage plus role constraints:

- translator: `disagree` requires comment
- reviewer2: `keep` requires comment
- non-translator: dirty target must be resolved before completion

## 8) UI Component Category (Segment Screen)

- `segment-content-left.tsx`
  - source/target/edited target view
  - update/keep actions for dirty target
  - track changes word-level diff

- `segment-errors-right.tsx`
  - dispatches to role-specific error card component
  - reviewer1 add/delete new error flow (max 3)

- `error-card-reviewer1.tsx`
- `error-card-translator.tsx`
- `error-card-reviewer2.tsx`
- `error-card-arbitrator.tsx`
  - each enforces role-specific UX and required fields

- `full-context-sidebar.tsx`
- `tb-matches-overlay.tsx`

## 9) Shared Types Category

Main shared definitions are in `src/types/index.ts`:

- role names (`RoleName`)
- severity scale (`Severity`)
- normalized error action union (`ErrorAction`)
- target state union (`TargetState`)
- cross-component props for segment viewer components

Rule of thumb:

- update `src/types/index.ts` first when changing action/state model
- then align service payload unions and role mapping functions

## 10) Constants and Mock Data Category

- `src/constants/index.ts`: API base URL and key constants
- `src/constants/segment-data.ts`: fallback segment mock data
- `src/constants/full-context-data.ts`
- `src/constants/tb-matches-data.ts`

Mock data is fallback-only and should not override API data when present.

## 11) Stage-by-Stage Behavioral Summary

### Reviewer 1

- accepts/rejects AI errors
- can edit an existing error (`edit` action payload)
- can add a new manual error
- can resolve dirty target via `Update` or `Keep`

### Translator

- agrees/disagrees with reviewer feedback
- disagree requires comment
- no dirty target resolution workflow

### Reviewer 2

- adopts translator (`remove`)
- holds decision (`keep`, with required comment)
- can modify error (`modify` -> API `edit`)

### Arbitrator

- upholds reviewer (`uphold`)
- upholds translator (`dismiss`)
- can revise error (`revise` -> API `edit`)

## 12) Common Pitfalls and Guardrails

- Do not break hooks order in `SegmentViewer` (all hooks must run before any return path).
- Preserve Stage 3/4 button labels even if semantics change.
- When adding action states, update all 3 places:
  - `types` union
  - role mapping functions
  - submit payload action unions in service types
- Keep query keys stable for cache invalidation.
- Keep API normalization in services, not in UI components.

## 13) Safe Change Checklist

Before finalizing feature changes in this repo:

1. Run `npm run type-check`.
2. Confirm role-specific action mapping still round-trips (API -> UI -> API).
3. Verify stage completion gating for all 4 roles.
4. Verify segment navigation does not reset state unexpectedly for same segment refetch.
5. Confirm button labels match product expectations.

## 14) Code Structure Guide (Tooling + Quality Gates)

This repo uses Husky + lint-staged + Prettier + ESLint + TypeScript as the default quality path.

### 14.1 NPM Scripts

From `package.json`:

- `npm run dev`: run Next.js dev server
- `npm run build`: production build
- `npm run start`: run production server
- `npm run lint`: run ESLint
- `npm run lint:fix`: run ESLint autofix
- `npm run format`: run Prettier write
- `npm run format:check`: run Prettier check
- `npm run type-check`: run `tsc --noEmit`
- `npm run prepare`: install Husky hooks

### 14.2 Husky + lint-staged

- Hook directory: `.husky/`
- Active pre-commit hook: `.husky/pre-commit`
- Pre-commit command: `npx lint-staged`

lint-staged rules in `package.json`:

- `*.{ts,tsx,js,jsx,json,css,md}` -> `prettier --write`
- `*.{ts,tsx,js,jsx}` -> `eslint --fix`
- `*.{ts,tsx}` -> `tsc --noEmit`

Implication:

- staged TypeScript/JS files are formatted and lint-fixed automatically
- staged TypeScript must type-check before commit passes

### 14.3 Prettier Configuration

From `.prettierrc`:

- plugin: `prettier-plugin-tailwindcss`
- `semi: true`
- `trailingComma: "es5"`
- `singleQuote: false`
- `tabWidth: 2`
- `printWidth: 80`

### 14.4 ESLint Configuration

From `eslint.config.mjs`:

- uses `eslint-config-next/core-web-vitals`
- uses `eslint-config-next/typescript`
- applies `eslint-config-prettier/flat` to avoid rule conflicts with Prettier
- ignores include:
  - `.next/**`
  - `out/**`
  - `build/**`
  - `next-env.d.ts`

### 14.5 TypeScript Configuration

From `tsconfig.json`:

- `strict: true`
- `noEmit: true`
- `moduleResolution: "bundler"`
- `jsx: "react-jsx"`
- path alias: `@/* -> ./src/*`
- includes Next-generated types under `.next/types/**`

### 14.6 Practical Workflow for Contributors

Recommended order before opening PR:

1. `npm run format`
2. `npm run lint`
3. `npm run type-check`
4. `npm run build` (for integration confidence)

If only staged-file checks are needed quickly, rely on pre-commit, but full repo checks should still be run before merge.

## 15) Folder-Level Code Structure

Primary folder intent:

- `src/app`: page routes, layouts, providers
- `src/components`: UI and feature components
- `src/components/job-segment`: segment review workspace
- `src/components/dashboard`: dashboard screens/widgets
- `src/hooks`: query/mutation hooks (React Query integration)
- `src/services`: API transport + mapping contracts
- `src/types`: shared type contracts
- `src/lib`: infrastructure helpers (axios, cookies)
- `src/constants`: static values and mock fallback data
- `src/utils`: utility helpers (`cn`, validation schemas, etc.)
- `src/assets`: local SVG/visual components

Dependency direction guideline:

- `components` can consume `hooks`, `types`, `utils`, `constants`
- `hooks` can consume `services`, `types`
- `services` can consume `lib`, `types`, `constants`
- `types` should stay dependency-light (shared foundation)
