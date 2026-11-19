import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { MutationCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { RouterProvider, createRouter } from "@tanstack/react-router"
import { routeTree } from "./route-tree"
import { ThemeProvider } from "./lib/theme"
import { notify } from "./lib/notify"
import { Toaster } from "./components/ui/toast"
import { ErrorPage, NotFoundPage } from "./components/status-pages"
import { ConfirmProvider } from "./components/confirm-dialog"
import "@fontsource-variable/inter"
import "@fontsource/spectral/400.css"
import "@fontsource/spectral/400-italic.css"
import "@fontsource/spectral/600.css"
import "@fontsource/spectral/700.css"
import "./index.css"

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 10_000 } },
  // Every failed mutation surfaces to the user unless it opts out with meta.silent.
  mutationCache: new MutationCache({
    onError: (error, _vars, _ctx, mutation) => {
      if (!mutation.meta?.silent) notify.error("Action failed", error)
    },
  }),
})

const router = createRouter({
  routeTree,
  defaultNotFoundComponent: NotFoundPage,
  defaultErrorComponent: ErrorPage,
})

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router
  }
}

declare module "@tanstack/react-query" {
  interface Register {
    mutationMeta: { silent?: boolean }
  }
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <Toaster>
          <ConfirmProvider>
            <RouterProvider router={router} />
          </ConfirmProvider>
        </Toaster>
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>
)
