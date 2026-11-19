import { Outlet } from "@tanstack/react-router"
import { MobileHeader, Sidebar } from "@/components/sidebar"

export default function Root() {
  return (
    <div className="flex h-dvh bg-background text-foreground">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <MobileHeader />
        <main className="app-backdrop flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
