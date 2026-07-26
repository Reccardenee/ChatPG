import { useState } from "react"
import { useCharacters } from "@/lib/api/characters"
import { useScenes, useSceneCharacters, useCreateScene, useStartScene, useEndScene } from "@/lib/api/scenes"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Plus, Play, Square } from "lucide-react"

export default function Scenes() {
  const { data: chars } = useCharacters()
  const [charId, setCharId] = useState("")
  const { data: scenes, isLoading } = useScenes(charId || undefined)
  const [showCreate, setShowCreate] = useState(false)

  const activeScenes = scenes?.filter((s) => s.status === "active") ?? []
  const endedScenes = scenes?.filter((s) => s.status === "ended") ?? []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Scenes</h1>
          <p className="text-muted-foreground text-sm">Manage scenes and multi-character interactions</p>
        </div>
        <Dialog open={showCreate} onOpenChange={setShowCreate}>
          <DialogTrigger>
            <Button disabled={!charId}>
              <Plus className="size-4 mr-2" /> Create Scene
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Create Scene</DialogTitle>
            </DialogHeader>
            <SceneForm charId={charId} onDone={() => setShowCreate(false)} />
          </DialogContent>
        </Dialog>
      </div>

      <Select value={charId} onValueChange={(v) => setCharId(v || "")}>
        <SelectTrigger className="w-64">
          <SelectValue placeholder="Select character" />
        </SelectTrigger>
        <SelectContent>
          {chars?.map((c) => (
            <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>
          ))}
        </SelectContent>
      </Select>

      {!charId ? (
        <p className="text-muted-foreground">Select a character to view their scenes</p>
      ) : isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : scenes && scenes.length > 0 ? (
        <Tabs defaultValue="active">
          <TabsList>
            <TabsTrigger value="active">Active ({activeScenes.length})</TabsTrigger>
            <TabsTrigger value="ended">Ended ({endedScenes.length})</TabsTrigger>
          </TabsList>
          <TabsContent value="active" className="space-y-3 mt-4">
            {activeScenes.map((s) => <SceneCard key={s.id} scene={s} />)}
          </TabsContent>
          <TabsContent value="ended" className="space-y-3 mt-4">
            {endedScenes.map((s) => <SceneCard key={s.id} scene={s} />)}
          </TabsContent>
        </Tabs>
      ) : (
        <p className="text-muted-foreground">No scenes yet. Create one!</p>
      )}
    </div>
  )
}

function SceneCard({ scene }: { scene: { id: string; name: string; description?: string; status: string; created_at: string } }) {
  const startScene = useStartScene()
  const endScene = useEndScene()
  const { data: participants } = useSceneCharacters(scene.id)
  const isActive = scene.status === "active"

  return (
    <Card>
      <CardContent className="p-4 flex items-center gap-4">
        <div className="flex-1">
          <div className="flex items-center gap-2">
            <Badge variant={isActive ? "default" : "secondary"}>{scene.status}</Badge>
            <span className="font-medium">{scene.name}</span>
          </div>
          {scene.description && <p className="text-sm text-muted-foreground mt-1">{scene.description}</p>}
          {participants && participants.length > 0 && (
            <p className="text-xs text-muted-foreground mt-1">
              Participants: {participants.map((p) => p.name).join(", ")}
            </p>
          )}
        </div>
        <div className="flex gap-2 shrink-0">
          {isActive ? (
            <Button variant="outline" size="sm" onClick={() => endScene.mutate(scene.id)}>
              <Square className="size-3 mr-1" /> End
            </Button>
          ) : (
            <Button variant="outline" size="sm" onClick={() => startScene.mutate(scene.id)}>
              <Play className="size-3 mr-1" /> Start
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

function SceneForm({ charId, onDone }: { charId: string; onDone: () => void }) {
  const create = useCreateScene()
  const [name, setName] = useState("")
  const [desc, setDesc] = useState("")

  const handleSubmit = async () => {
    if (!name.trim()) return
    await create.mutateAsync({ character_id: charId, name, description: desc })
    onDone()
  }

  return (
    <div className="space-y-4">
      <Input placeholder="Scene Name *" value={name} onChange={(e) => setName(e.target.value)} />
      <Textarea placeholder="Description" value={desc} onChange={(e) => setDesc(e.target.value)} />
      <Button className="w-full" onClick={handleSubmit} disabled={!name.trim() || create.isPending}>
        Create
      </Button>
    </div>
  )
}
