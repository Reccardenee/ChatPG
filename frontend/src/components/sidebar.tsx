import { useState } from "react"
import { Link, useLocation } from "@tanstack/react-router"
import { useHealth, useHealthLlm } from "@/lib/api/health"
import { useTheme } from "@/lib/theme"
import { cn } from "@/lib/utils"
import {
  Bot, MessageSquare, Users, Map, Brain, LayoutDashboard,
  Moon, Sun, Menu, X,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet"

const navItems = [
  { label: "Dashboard", path: "/", icon: LayoutDashboard },
  { label: "Characters", path: "/characters", icon: Users },
  { label: "Chat", path: "/chat", icon: MessageSquare },
  { label: "Scenes", path: "/scenes", icon: Map },
  { label: "Memories", path: "/memories", icon: Brain },
]

function NavLinks({ onClick }: { onClick?: () => void }) {
  const location = useLocation()
  return (
    <>
      {navItems.map((item) => (
        <Link
          key={item.path}
          to={item.path}
          onClick={onClick}
          className={cn(
            "flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors",
            location.pathname === item.path
              ? "bg-accent text-accent-foreground font-medium"
              : "hover:bg-muted text-muted-foreground hover:text-foreground"
          )}
        >
          <item.icon className="size-4" />
          {item.label}
        </Link>
      ))}
    </>
  )
}

function StatusFooter() {
  const { data: health } = useHealth()
  const { data: llmHealth } = useHealthLlm()
  const { theme, toggle } = useTheme()

  return (
    <div className="p-3 border-t border-border space-y-1.5 text-xs">
      <button
        onClick={toggle}
        className="flex items-center gap-2 w-full px-2 py-1.5 rounded hover:bg-muted transition-colors text-muted-foreground hover:text-foreground"
      >
        {theme === "dark" ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}
        {theme === "dark" ? "Light mode" : "Dark mode"}
      </button>
      <div className="flex items-center gap-2 px-2">
        <span className={cn("size-2 rounded-full", health ? "bg-green-500" : "bg-red-500")} />
        <span className="text-muted-foreground">Backend: {health ? "connected" : "down"}</span>
      </div>
      <div className="flex items-center gap-2 px-2">
        <span className={cn("size-2 rounded-full", llmHealth?.status === "ok" ? "bg-green-500" : "bg-yellow-500")} />
        <span className="text-muted-foreground">
          LLM: {llmHealth?.status === "ok" ? llmHealth.provider : "unreachable"}
        </span>
      </div>
      <p className="text-muted-foreground px-2 pt-1">v0.5.0 · Local-first</p>
    </div>
  )
}

export function Sidebar() {
  const [open, setOpen] = useState(false)

  return (
    <>
      <button
        className="lg:hidden fixed top-3 left-3 z-50 size-9 flex items-center justify-center rounded-md bg-background border border-border shadow"
        onClick={() => setOpen(true)}
      >
        <Menu className="size-4" />
      </button>

      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="w-60 p-0">
          <div className="flex flex-col h-full">
            <div className="p-4 border-b border-border flex items-center justify-between">
              <div>
                <h1 className="text-lg font-bold flex items-center gap-2">
                  <Bot className="size-5" /> ARE
                </h1>
                <p className="text-xs text-muted-foreground">AI Roleplay Engine</p>
              </div>
              <Button size="icon" variant="ghost" onClick={() => setOpen(false)}>
                <X className="size-4" />
              </Button>
            </div>
            <nav className="flex-1 p-2 space-y-1">
              <NavLinks onClick={() => setOpen(false)} />
            </nav>
            <StatusFooter />
          </div>
        </SheetContent>
      </Sheet>

      <aside className="w-60 border-r border-border bg-muted/30 flex flex-col shrink-0 max-lg:hidden">
        <div className="p-4 border-b border-border">
          <h1 className="text-lg font-bold flex items-center gap-2">
            <Bot className="size-5" /> ARE
          </h1>
          <p className="text-xs text-muted-foreground">AI Roleplay Engine</p>
        </div>
        <nav className="flex-1 p-2 space-y-1">
          <NavLinks />
        </nav>
        <StatusFooter />
      </aside>
    </>
  )
}
