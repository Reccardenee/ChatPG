import { useNavigate } from "@tanstack/react-router"
import { useCharacters } from "@/lib/api/characters"
import { useScenes } from "@/lib/api/scenes"
import { useMemories } from "@/lib/api/memories"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { Plus, MessageSquare, Users, Map, Brain } from "lucide-react"

export default function Dashboard() {
  const navigate = useNavigate()
  const { data: chars, isLoading: charsLoading } = useCharacters()

  const firstCharId = chars?.[0]?.id
  const { data: scenes } = useScenes(firstCharId)
  const { data: memories } = useMemories(firstCharId)

  const charCount = chars?.length ?? 0
  const sceneCount = scenes?.length ?? 0
  const activeCount = scenes?.filter((s) => s.status === "active").length ?? 0
  const memoryCount = memories?.length ?? 0

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <p className="text-muted-foreground text-sm">Overview of your roleplay world</p>
      </div>

      <div className="grid grid-cols-4 gap-4">
        <MetricCard icon={Users} value={charCount} label="Characters" isLoading={charsLoading} />
        <MetricCard icon={Map} value={sceneCount} label="Scenes" delta={`${activeCount} active`} isLoading={!scenes} />
        <MetricCard icon={MessageSquare} value="-" label="Messages" isLoading={false} />
        <MetricCard icon={Brain} value={memoryCount} label="Memories" isLoading={!memories} />
      </div>

      <div className="grid grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Quick Actions</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <Button className="w-full justify-start" variant="outline" onClick={() => navigate({ to: "/characters" })}>
              <Plus className="size-4 mr-2" /> New Character
            </Button>
            <Button className="w-full justify-start" variant="outline" onClick={() => navigate({ to: "/scenes" })}>
              <Plus className="size-4 mr-2" /> New Scene
            </Button>
            <Button className="w-full justify-start" variant="outline" onClick={() => navigate({ to: "/chat" })}>
              <MessageSquare className="size-4 mr-2" /> Start Chatting
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Characters Overview</CardTitle>
          </CardHeader>
          <CardContent>
            {charsLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : chars && chars.length > 0 ? (
              <div className="grid grid-cols-4 gap-3">
                {chars.slice(0, 8).map((c) => (
                  <div key={c.id} className="text-center p-2">
                    <AvatarCircle name={c.name} />
                    <p className="text-xs mt-1 truncate">{c.name}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No characters yet. Create one!</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function MetricCard({
  icon: Icon,
  value,
  label,
  delta,
  isLoading,
}: {
  icon: React.ComponentType<{ className?: string }>
  value: string | number
  label: string
  delta?: string
  isLoading: boolean
}) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-muted">
            <Icon className="size-5 text-muted-foreground" />
          </div>
          <div>
            <div className="min-h-[28px] flex items-center">
              {isLoading ? (
                <Skeleton className="h-7 w-12" />
              ) : (
                <p className="text-2xl font-bold">{value}</p>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              {label}
              {delta && <span className="text-green-500 ml-1">{delta}</span>}
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function AvatarCircle({ name }: { name: string }) {
  const hash = name.split("").reduce((a, c) => a + c.charCodeAt(0), 0)
  const hue = hash % 360
  const initial = name[0]?.toUpperCase() ?? "?"
  return (
    <div
      className="size-10 rounded-full flex items-center justify-center text-white text-sm font-bold mx-auto"
      style={{ backgroundColor: `hsl(${hue}, 60%, 50%)` }}
    >
      {initial}
    </div>
  )
}
