MosAIQ LQA Frontend

Overview

This is the web frontend for MosAIQ LQA, built with Next.js, React, TypeScript, Tailwind CSS, and Redux. It provides role-based dashboards and workflows for project managers and linguists, including project management, job tracking, translation/review editors, and client management.

Getting Started

1) Prerequisites
- Node.js 18+ (recommend LTS)
- npm 9+ or pnpm/yarn

2) Install dependencies
```bash
npm install
```

3) Run the development server
```bash
npm run dev
```
The app will be available at http://localhost:3000.

4) Build for production
```bash
npm run build
npm run start
```

Environment

Create a `.env.local` file in the project root if you need to override defaults. Common variables:
- NEXT_PUBLIC_API_BASE_URL: Base URL for the backend API

Project Structure

- `app/` Next.js App Router pages and layouts
- `components/` Reusable UI and feature components
- `services/` API clients and typed service functions
- `reactQuery/` Data fetching hooks
- `store/` Redux store and slices
- `hooks/` Reusable React hooks
- `types/` Shared TypeScript types

Useful Scripts

- `npm run dev` Start dev server
- `npm run build` Build production output
- `npm run start` Start production server
- `npm run lint` Lint the codebase

Coding Guidelines

- TypeScript first. Avoid `any` where possible.
- Keep components small and focused. Prefer composition over complex props.
- Match existing Tailwind utility style and spacing.
- Use toasts for user-facing errors; log details to console for debugging.

Notes

- Linguist users see a focused dashboard without the admin sidebar/header.
- Projects is the landing view for non-linguist roles.
- Tables share a consistent look, with filters and pagination where applicable.

Contributing

Open a feature branch from `main`, commit with clear messages, and open a pull request. Keep edits scoped and include a brief description of the change and any UI impacts.



