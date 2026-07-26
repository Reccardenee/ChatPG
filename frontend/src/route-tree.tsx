import { RootRoute, Route } from "@tanstack/react-router"
import Root from "./routes/__root"
import Dashboard from "./routes/index"
import Characters from "./routes/characters"
import Chat from "./routes/chat"
import Scenes from "./routes/scenes"
import Memories from "./routes/memories"

const rootRoute = new RootRoute({
  component: Root,
})

const dashboardRoute = new Route({
  getParentRoute: () => rootRoute,
  path: "/",
  component: Dashboard,
})

const charactersRoute = new Route({
  getParentRoute: () => rootRoute,
  path: "/characters",
  component: Characters,
})

const chatRoute = new Route({
  getParentRoute: () => rootRoute,
  path: "/chat",
  component: Chat,
})

const scenesRoute = new Route({
  getParentRoute: () => rootRoute,
  path: "/scenes",
  component: Scenes,
})

const memoriesRoute = new Route({
  getParentRoute: () => rootRoute,
  path: "/memories",
  component: Memories,
})

export const routeTree = rootRoute.addChildren([
  dashboardRoute,
  charactersRoute,
  chatRoute,
  scenesRoute,
  memoriesRoute,
])
