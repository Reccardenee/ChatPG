import type { ComponentType } from "react"
import { Link } from "@tanstack/react-router"
import { useCharacters } from "@/lib/api/characters"
import { useStats } from "@/lib/api/health"
import { useRecentSessions } from "@/lib/api/chat"
import { useLatestActiveScene } from "@/lib/api/scenes"
import { ModelStatus } from "@/components/model-status"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { CharacterAvatar } from "@/components/character-avatar"
import {
  ArrowRight, Brain, Map as MapIcon, MessageSquare, Plus, Upload, Users,
} from "lucide-react"
import type { SessionSummary } from "@/types/api"

export default function Dashboard() {
  const { data: chars, isLoading: charsLoading } = useCharacters()
  const { data: stats, isLoading: statsLoading } = useStats()
  const { data: sessions, isLoading: sessionsLoading } = useRecentSessions()
  const { data: activeScene } = useLatestActiveScene()
  const noCharacters = chars?.length === 0
  const activeCharacter = chars?.find((character) => character.id === activeScene?.character_id)
  const activeSessionId = activeScene?.session_id ?? undefined
  const recent = sessions?.filter((session) => session.session_id !== activeSessionId) ?? []

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Dashboard</h1>
        <p className="text-sm text-muted-foreground">Overview of your roleplay world</p>
      </div>

      {noCharacters ? (
        <Onboarding />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="min-w-0 space-y-4 lg:col-span-2">
            {activeScene && activeCharacter && (
              <Card className="gap-3 border border-primary/25 bg-primary/5">
                <CardHeader>
                  <p className="flex items-center gap-2 text-sm text-gold"><MapIcon className="size-4" /> Active scene</p>
                  <CardTitle className="break-words font-serif text-2xl">{activeScene.name || "Untitled scene"}</CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col items-start gap-3">
                  <p className="text-sm font-medium">{activeCharacter.name}</p>
                  {(activeScene.last_message || activeScene.description) && (
                    <p className="line-clamp-2 text-sm text-muted-foreground">{activeScene.last_message || activeScene.description}</p>
                  )}
                  <Button className="min-h-11" render={<Link to="/chat" search={{ character: activeScene.character_id, scene: activeScene.id, session: activeSessionId }} />} nativeButton={false}>
                    {activeSessionId ? "Resume scene" : "Play scene"} <ArrowRight className="size-4" />
                  </Button>
                </CardContent>
              </Card>
            )}
            <Card>
              <CardHeader>
                <CardTitle className="font-serif text-lg">Recent conversations</CardTitle>
              </CardHeader>
              <CardContent>
                {sessionsLoading ? (
                  <div className="space-y-2">
                    <Skeleton className="h-14 w-full" />
                    <Skeleton className="h-14 w-full" />
                  </div>
                ) : recent.length > 0 ? (
                  <ul className="divide-y divide-border">
                    {recent.map((s) => <RecentSession key={s.session_id} session={s} />)}
                  </ul>
                ) : activeSessionId ? (
                  <p className="text-sm text-muted-foreground">No other conversations yet.</p>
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
          </div>

          <div className="space-y-6">
            <ModelStatus showReady />
            <Card>
              <CardHeader>
                <CardTitle className="font-serif text-lg">Quick Actions</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                <Button className="w-full justify-start" variant="outline" render={<Link to="/characters" search={{ action: "create" }} />} nativeButton={false}>
                  <Plus className="size-4" /> New Character
                </Button>
                <Button className="w-full justify-start" variant="outline" render={<Link to="/scenes" search={{ action: "create", character: activeCharacter?.id ?? (chars?.length === 1 ? chars[0].id : undefined) }} />} nativeButton={false}>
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

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <MetricCard icon={Users} value={stats?.characters} label="Characters" isLoading={statsLoading} />
        <MetricCard icon={MapIcon} value={stats?.scenes} label="Scenes" delta={stats ? `${stats.active_scenes} active` : undefined} isLoading={statsLoading} />
        <MetricCard icon={MessageSquare} value={stats?.messages} label="Messages" isLoading={statsLoading} />
        <MetricCard icon={Brain} value={stats?.memories} label="Memories" isLoading={statsLoading} />
      </div>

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
          <p className="flex min-w-0 flex-col gap-0.5 text-sm sm:flex-row sm:items-center sm:gap-2">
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

function Onboarding() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="font-serif text-2xl">Start your first conversation</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap gap-2">
          <Button className="min-h-11" render={<Link to="/characters" search={{ action: "create" }} />} nativeButton={false}>
            Create &amp; chat <ArrowRight className="size-4" />
          </Button>
          <Button className="min-h-11" variant="outline" render={<Link to="/characters" search={{ action: "import" }} />} nativeButton={false}>
            <Upload className="size-4" /> Import a sheet
          </Button>
        </div>
        <ModelStatus />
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
    <Card size="sm">
      <CardContent>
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
