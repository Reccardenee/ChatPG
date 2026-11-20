import { useState } from "react"
import { Link, useLocation } from "@tanstack/react-router"
import { useHealth, useHealthLlm } from "@/lib/api/health"
import { useTheme } from "@/lib/theme"
import { cn } from "@/lib/utils"
import { Brain, BookMarked, LayoutDashboard, Map, Menu, MessageSquare, Moon, Sparkles, Sun, Users } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet"

const navItems = [
  { label: "Dashboard", path: "/", icon: LayoutDashboard },
  { label: "Characters", path: "/characters", icon: Users },
  { label: "Chat", path: "/chat", icon: MessageSquare },
  { label: "Scenes", path: "/scenes", icon: Map },
  { label: "Memories", path: "/memories", icon: Brain },
  { label: "Lorebook", path: "/documents", icon: BookMarked },
] as const

function Brand() {
  return (
    <div>
      <p className="flex items-center gap-2 font-serif text-xl font-semibold tracking-tight">
        <Sparkles className="size-5 text-gold" /> ARE
      </p>
      <p className="text-xs text-muted-foreground">AI Roleplay Engine</p>
    </div>
  )
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const location = useLocation()
  return (
    <>
      {navItems.map((item) => {
        const active = location.pathname === item.path
        return (
          <Link
            key={item.path}
            to={item.path}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-3 rounded-md border-l-2 px-3 py-2 text-sm transition-colors",
              active
                ? "border-primary bg-primary/10 font-medium text-foreground"
                : "border-transparent text-muted-foreground hover:bg-muted hover:text-foreground"
            )}
          >
            <item.icon className={cn("size-4", active && "text-primary")} />
            {item.label}
          </Link>
        )
      })}
    </>
  )
}

function StatusFooter() {
  const health = useHealth()
  const llmHealth = useHealthLlm()
  const { theme, toggle } = useTheme()
  // React Query keeps the last good data while a refetch fails, so check the
  // current status instead of the cached payload.
  const backendUp = health.isSuccess
  const llmUp = llmHealth.isSuccess && llmHealth.data.status === "ok"
  const provider = llmHealth.data?.provider ?? "LLM"

  return (
    <div className="space-y-1.5 border-t border-border p-3 text-xs">
      <button
        onClick={toggle}
        className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        {theme === "dark" ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}
        {theme === "dark" ? "Light mode" : "Dark mode"}
      </button>
      <div className="flex items-center gap-2 px-2" title={backendUp ? "API reachable" : "Start the backend on port 8000"}>
        <span className={cn("size-2 rounded-full", backendUp ? "bg-green-500" : "bg-red-500")} />
        <span className="text-muted-foreground">Backend: {backendUp ? "connected" : "down"}</span>
      </div>
      <div
        className="flex items-center gap-2 px-2"
        title={llmUp ? `${provider} is responding` : llmHealth.data?.message || "The language model is not reachable"}
      >
        <span className={cn("size-2 rounded-full", llmHealth.isLoading ? "bg-muted-foreground" : llmUp ? "bg-green-500" : "bg-amber-500")} />
        <span className="text-muted-foreground">
          LLM: {llmHealth.isLoading ? "checking…" : llmUp ? provider : `${provider} offline`}
        </span>
      </div>
      <p className="px-2 pt-1 text-muted-foreground">v{__APP_VERSION__} · Local-first</p>
    </div>
  )
}

/** Desktop sidebar (lg and up). */
export function Sidebar() {
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-border bg-card/40 max-lg:hidden">
      <div className="border-b border-border p-4">
        <Brand />
      </div>
      <nav className="flex-1 space-y-1 p-2" aria-label="Main">
        <NavLinks />
      </nav>
      <StatusFooter />
    </aside>
  )
}

/** Top bar with a slide-in menu, below lg. */
export function MobileHeader() {
  const [open, setOpen] = useState(false)
  return (
    <header className="flex items-center gap-3 border-b border-border bg-card/40 px-3 py-2 lg:hidden">
      <Button size="icon" variant="ghost" onClick={() => setOpen(true)} aria-label="Open menu">
        <Menu className="size-5" />
      </Button>
      <p className="flex items-center gap-2 font-serif text-lg font-semibold">
        <Sparkles className="size-4 text-gold" /> ARE
      </p>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="w-64 p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <div className="flex h-full flex-col">
            <div className="border-b border-border p-4">
              <Brand />
            </div>
            <nav className="flex-1 space-y-1 p-2" aria-label="Main">
              <NavLinks onNavigate={() => setOpen(false)} />
            </nav>
            <StatusFooter />
          </div>
        </SheetContent>
      </Sheet>
    </header>
  )
}
