import { createRootRoute, createRoute, lazyRouteComponent } from "@tanstack/react-router"
import Root from "./routes/__root"

// Each page is its own chunk, loaded on first visit.
const rootRoute = createRootRoute({ component: Root })

const dashboardRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: lazyRouteComponent(() => import("./routes/index")),
})

const charactersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/characters",
  validateSearch: (search: Record<string, unknown>): { action?: "create" | "import" } => ({
    action: search.action === "create" || search.action === "import" ? search.action : undefined,
  }),
  component: lazyRouteComponent(() => import("./routes/characters")),
})

export interface ChatSearch {
  character?: string
  scene?: string
  session?: string
}

const optionalString = (value: unknown) => (typeof value === "string" && value ? value : undefined)

const chatRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/chat",
  validateSearch: (search: Record<string, unknown>): ChatSearch => ({
    character: optionalString(search.character),
    scene: optionalString(search.scene),
    session: optionalString(search.session),
  }),
  component: lazyRouteComponent(() => import("./routes/chat")),
})

const scenesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/scenes",
  validateSearch: (search: Record<string, unknown>): { action?: "create"; character?: string } => ({
    action: search.action === "create" ? "create" : undefined,
    character: optionalString(search.character),
  }),
  component: lazyRouteComponent(() => import("./routes/scenes")),
})

const memoriesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/memories",
  component: lazyRouteComponent(() => import("./routes/memories")),
})

const documentsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/documents",
  component: lazyRouteComponent(() => import("./routes/documents")),
})

export const routeTree = rootRoute.addChildren([
  dashboardRoute,
  charactersRoute,
  chatRoute,
  scenesRoute,
  memoriesRoute,
  documentsRoute,
])
