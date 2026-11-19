import type { ComponentType } from "react"
import { Link } from "@tanstack/react-router"
import { useCharacters } from "@/lib/api/characters"
import { useHealthLlm, useStats } from "@/lib/api/health"
import { useRecentSessions } from "@/lib/api/chat"
import { cn } from "@/lib/utils"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { CharacterAvatar } from "@/components/character-avatar"
import {
  ArrowRight, Brain, Cpu, Map as MapIcon, MessageSquare, Plus, Upload, Users,
} from "lucide-react"
import type { SessionSummary } from "@/types/api"

export default function Dashboard() {
  const { data: chars, isLoading: charsLoading } = useCharacters()
  const { data: stats, isLoading: statsLoading } = useStats()
  const { data: sessions, isLoading: sessionsLoading } = useRecentSessions()
  const noCharacters = !charsLoading && (chars?.length ?? 0) === 0

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Dashboard</h1>
        <p className="text-sm text-muted-foreground">Overview of your roleplay world</p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <MetricCard icon={Users} value={stats?.characters} label="Characters" isLoading={statsLoading} />
        <MetricCard
          icon={MapIcon}
          value={stats?.scenes}
          label="Scenes"
          delta={stats ? `${stats.active_scenes} active` : undefined}
          isLoading={statsLoading}
        />
        <MetricCard icon={MessageSquare} value={stats?.messages} label="Messages" isLoading={statsLoading} />
        <MetricCard icon={Brain} value={stats?.memories} label="Memories" isLoading={statsLoading} />
      </div>

      {noCharacters ? (
        <Onboarding />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="font-serif text-lg">Continue</CardTitle>
            </CardHeader>
            <CardContent>
              {sessionsLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-14 w-full" />
                  <Skeleton className="h-14 w-full" />
                </div>
              ) : sessions && sessions.length > 0 ? (
                <ul className="divide-y divide-border">
                  {sessions.map((s) => <RecentSession key={s.session_id} session={s} />)}
                </ul>
              ) : (
                <div className="flex flex-col items-start gap-3 text-sm text-muted-foreground">
                  No conversations yet.
                  <Button render={<Link to="/chat" />} nativeButton={false} variant="outline" size="sm">
                    <MessageSquare className="size-3.5" /> Start Chatting
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          <div className="space-y-6">
            <LlmStatusCard />
            <Card>
              <CardHeader>
                <CardTitle className="font-serif text-lg">Quick Actions</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                <Button className="w-full justify-start" variant="outline" render={<Link to="/characters" />} nativeButton={false}>
                  <Plus className="size-4" /> New Character
                </Button>
                <Button className="w-full justify-start" variant="outline" render={<Link to="/scenes" />} nativeButton={false}>
                  <Plus className="size-4" /> New Scene
                </Button>
                <Button className="w-full justify-start" variant="outline" render={<Link to="/chat" />} nativeButton={false}>
                  <MessageSquare className="size-4" /> Start Chatting
                </Button>
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {!noCharacters && (
        <Card>
          <CardHeader>
            <CardTitle className="font-serif text-lg">Characters Overview</CardTitle>
          </CardHeader>
          <CardContent>
            {charsLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : (
              <div className="flex flex-wrap gap-4">
                {chars?.slice(0, 12).map((c) => (
                  <Link
                    key={c.id}
                    to="/chat"
                    search={{ character: c.id }}
                    className="w-20 rounded-lg p-2 text-center transition-colors hover:bg-muted"
                    title={`Chat with ${c.name}`}
                  >
                    <CharacterAvatar name={c.name} className="mx-auto" />
                    <p className="mt-1 truncate text-xs">{c.name}</p>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}

function timeAgo(iso: string): string {
  const seconds = (Date.now() - new Date(iso).getTime()) / 1000
  if (!Number.isFinite(seconds)) return ""
  const units: [number, string][] = [[86400, "d"], [3600, "h"], [60, "m"]]
  for (const [size, label] of units) {
    if (seconds >= size) return `${Math.floor(seconds / size)}${label} ago`
  }
  return "just now"
}

function RecentSession({ session }: { session: SessionSummary }) {
  return (
    <li>
      <Link
        to="/chat"
        search={{ character: session.character_id, scene: session.scene_id ?? undefined, session: session.session_id }}
        className="flex items-center gap-3 rounded-lg px-2 py-3 transition-colors hover:bg-muted"
      >
        <CharacterAvatar name={session.character_name} className="size-9 text-xs" />
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm">
            <span className="font-serif font-semibold">{session.character_name}</span>
            {session.scene_name && (
              <span className="flex items-center gap-1 truncate text-xs text-muted-foreground">
                <MapIcon className="size-3 text-gold" /> {session.scene_name}
              </span>
            )}
          </p>
          <p className="truncate text-xs text-muted-foreground">{session.last_message}</p>
        </div>
        <span className="shrink-0 text-xs text-muted-foreground">{timeAgo(session.updated_at)}</span>
      </Link>
    </li>
  )
}

function LlmStatusCard() {
  const llm = useHealthLlm()
  const up = llm.isSuccess && llm.data.status === "ok"
  return (
    <Card>
      <CardContent className="flex items-start gap-3 p-4">
        <div className={cn("rounded-lg p-2", up ? "bg-green-500/10" : "bg-amber-500/10")}>
          <Cpu className={cn("size-5", up ? "text-green-500" : "text-amber-500")} />
        </div>
        <div className="text-sm">
          <p className="font-medium">
            {llm.isLoading ? "Checking the language model…" : up ? `${llm.data?.provider} is ready` : `${llm.data?.provider ?? "LLM"} is offline`}
          </p>
          {!llm.isLoading && !up && (
            <p className="mt-1 text-xs text-muted-foreground">
              Start KoboldCpp (or Ollama) or set <code className="font-mono">LLM_PROVIDER</code> in{" "}
              <code className="font-mono">backend/.env</code>. DM commands like <code className="font-mono">/narrate</code> work without it.
            </p>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

function Onboarding() {
  const steps = [
    { icon: Users, title: "Create a character", text: "Give them a persona, a world and a voice.", to: "/characters" as const, cta: "Create" },
    { icon: Upload, title: "…or import a sheet", text: "JSON, YAML, Markdown or PDF character sheets.", to: "/characters" as const, cta: "Import" },
    { icon: MessageSquare, title: "Start the conversation", text: "Chat, narrate with /narrate, add NPCs to a scene.", to: "/chat" as const, cta: "Open chat" },
  ]
  return (
    <Card>
      <CardHeader>
        <CardTitle className="font-serif text-xl">Welcome, game master</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4 md:grid-cols-3">
        {steps.map((step, i) => (
          <div key={step.title} className="flex flex-col gap-2 rounded-xl border border-border p-4">
            <div className="flex items-center gap-2">
              <span className="flex size-6 items-center justify-center rounded-full bg-primary/15 text-xs font-semibold text-primary">
                {i + 1}
              </span>
              <step.icon className="size-4 text-gold" />
            </div>
            <p className="font-serif font-semibold">{step.title}</p>
            <p className="flex-1 text-sm text-muted-foreground">{step.text}</p>
            <Button render={<Link to={step.to} />} nativeButton={false} variant="outline" size="sm" className="self-start">
              {step.cta} <ArrowRight className="size-3.5" />
            </Button>
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

function MetricCard({
  icon: Icon,
  value,
  label,
  delta,
  isLoading,
}: {
  icon: ComponentType<{ className?: string }>
  value: number | undefined
  label: string
  delta?: string
  isLoading: boolean
}) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-primary/10 p-2">
            <Icon className="size-5 text-primary" />
          </div>
          <div>
            <div className="flex min-h-[32px] items-center">
              {isLoading ? (
                <Skeleton className="h-7 w-12" />
              ) : (
                <p className="font-serif text-3xl font-semibold" data-testid={`metric-${label.toLowerCase()}`}>{value ?? "–"}</p>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              {label}
              {delta && <span className="ml-1 text-gold">{delta}</span>}
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
