# ARE frontend

React 19 + TypeScript + Vite UI for ChatPG (TanStack Router/Query, Tailwind v4, shadcn/ui on Base UI).

## Scripts

| Command | What it does |
|---------|--------------|
| `npm run dev` | Dev server on http://localhost:5173, `/api` proxied to the backend |
| `npm run typecheck` | `tsc -b` (strict mode) |
| `npm run build` | Type check and production build into `dist/` |
| `npm run lint` | oxlint |
| `npm run e2e:install` | Install the Playwright browser (once) |
| `npm run test:e2e` | Playwright E2E: starts its own backend (port 8765, `backend/e2e.db`) and frontend (port 5174) |

## Configuration

- `BACKEND_URL`: where the dev/preview proxy forwards `/api` (default `http://127.0.0.1:8000`).
- `VITE_API_URL`: call the backend directly instead of through the proxy (the backend must allow the origin in `CORS_ORIGINS`).
- `E2E_PYTHON`, `E2E_API_PORT`, `E2E_WEB_PORT`: override the E2E servers.

## Layout

- `src/lib/api`: typed API client (`client.ts`), React Query hooks and query keys
- `src/types/api.ts`: mirrors the backend Pydantic schemas
- `src/routes`: pages (dashboard, characters, chat, scenes, memories)
- `src/components/ui`: shadcn/ui components
