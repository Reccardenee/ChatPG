import { Outlet } from "@tanstack/react-router"
import { Sidebar } from "@/components/sidebar"

export default function Root() {
  return (
    <div className="flex h-dvh bg-background text-foreground">
      <Sidebar />
      <main className="flex-1 overflow-y-auto p-6">
        <Outlet />
      </main>
    </div>
  )
}
