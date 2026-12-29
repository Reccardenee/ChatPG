import { useMemo, useState } from "react"
import { Link, useNavigate, useSearch } from "@tanstack/react-router"
import { useCharacters } from "@/lib/api/characters"
import {
  useAddSceneCharacter,
  useCreateScene,
  useDeleteScene,
  useEndScene,
  useRemoveSceneCharacter,
  useScenes,
  useStartScene,
  useUpdateScene,
} from "@/lib/api/scenes"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { CharacterSelect } from "@/components/character-select"
import { EmptyState } from "@/components/empty-state"
import { useConfirm } from "@/components/confirm-dialog"
import { Map as MapIcon, MessageSquare, Pencil, Play, Plus, Square, Trash2, UserPlus, Users, X } from "lucide-react"
import type { Character, Scene } from "@/types/api"

export default function Scenes() {
  const search = useSearch({ from: "/scenes" })
  const navigate = useNavigate({ from: "/scenes" })
  const [charId, setCharId] = useState(search.character ?? "")
  const { data: scenes, isLoading } = useScenes(charId || undefined)
  const { data: chars } = useCharacters()
  const byId = useMemo(() => new Map((chars ?? []).map((c) => [c.id, c])), [chars])
  const [showCreate, setShowCreate] = useState(false)
  const openCreate = showCreate || search.action === "create"
  const closeCreate = () => {
    setShowCreate(false)
    if (search.action) void navigate({ search: { character: charId || undefined }, replace: true })
  }

  const activeScenes = scenes?.filter((s) => s.status === "active") ?? []
  const endedScenes = scenes?.filter((s) => s.status === "ended") ?? []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h1 className="text-3xl font-bold">Scenes</h1>
          <p className="text-muted-foreground text-sm">Manage scenes and multi-character interactions</p>
        </div>
        <Dialog open={openCreate} onOpenChange={(open) => open ? setShowCreate(true) : closeCreate()}>
          <DialogTrigger disabled={!charId} render={<Button />}>
            <Plus className="size-4 mr-2" /> Create Scene
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Create Scene</DialogTitle>
            </DialogHeader>
            <div className="space-y-3">
              <CharacterSelect value={charId} onChange={setCharId} className="w-full" />
              <SceneForm charId={charId} onDone={closeCreate} />
            </div>
          </DialogContent>
        </Dialog>
      </div>

      <CharacterSelect value={charId} onChange={setCharId} />

      {!charId ? (
        <EmptyState icon={Users} title="Select a character to view their scenes" description="Scenes belong to a character; other characters can join as participants." />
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
            {activeScenes.map((s) => <SceneCard key={s.id} scene={s} byId={byId} />)}
          </TabsContent>
          <TabsContent value="ended" className="space-y-3 mt-4">
            {endedScenes.map((s) => <SceneCard key={s.id} scene={s} byId={byId} />)}
          </TabsContent>
        </Tabs>
      ) : (
        <EmptyState
          icon={MapIcon}
          title="No scenes yet"
          description="A scene gives the conversation a place and a situation, and lets several characters take part."
          action={<Button variant="outline" onClick={() => setShowCreate(true)}><Plus className="size-4" /> New scene</Button>}
        />
      )}
    </div>
  )
}

function SceneCard({ scene, byId }: { scene: Scene; byId: Map<string, Character> }) {
  const startScene = useStartScene()
  const endScene = useEndScene()
  const deleteScene = useDeleteScene()
  const addParticipant = useAddSceneCharacter()
  const removeParticipant = useRemoveSceneCharacter()
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(false)
  const confirm = useConfirm()
  const isActive = scene.status === "active"
  const participants = scene.character_ids
    .map((id) => byId.get(id))
    .filter((c): c is Character => c !== undefined)

  if (editing) {
    return (
      <Card>
        <CardContent className="p-4">
          <SceneForm charId={scene.character_id} initial={scene} onDone={() => setEditing(false)} />
        </CardContent>
      </Card>
    )
  }

  const handleDelete = async () => {
    const ok = await confirm({
      title: `Delete "${scene.name || "Untitled scene"}"?`,
      description: "The conversation history of this scene is kept.",
      confirmLabel: "Delete",
      destructive: true,
    })
    if (ok) deleteScene.mutate(scene.id)
  }

  return (
    <Card data-testid="scene-card" className="py-0">
      <CardContent className="p-4 space-y-3">
        <div className="flex items-start gap-4">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <Badge variant={isActive ? "default" : "secondary"}>{scene.status}</Badge>
              <span className="font-serif text-lg font-semibold">{scene.name || "Untitled scene"}</span>
            </div>
            {scene.description && <p className="text-sm text-muted-foreground mt-1">{scene.description}</p>}
          </div>
          <div className="flex gap-1 shrink-0">
            <Button
              size="sm"
              variant="secondary"
              render={<Link to="/chat" search={{ character: scene.character_id, scene: scene.id }} />}
              nativeButton={false}
            >
              <MessageSquare className="size-3" /> Play
            </Button>
            {isActive ? (
              <Button variant="outline" size="sm" onClick={() => endScene.mutate(scene.id)} disabled={endScene.isPending}>
                <Square className="size-3 mr-1" /> End
              </Button>
            ) : (
              <Button variant="outline" size="sm" onClick={() => startScene.mutate(scene.id)} disabled={startScene.isPending}>
                <Play className="size-3 mr-1" /> Start
              </Button>
            )}
            <Button variant="ghost" size="icon-sm" onClick={() => setEditing(true)} aria-label="Edit scene">
              <Pencil className="size-3.5" />
            </Button>
            <Button variant="ghost" size="icon-sm" onClick={handleDelete} aria-label="Delete scene">
              <Trash2 className="size-3.5 text-destructive" />
            </Button>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap text-xs">
          <span className="text-muted-foreground">Participants:</span>
          {participants.map((p) => (
            <Badge key={p.id} variant="outline" className="gap-1">
              {p.name}
              {p.id !== scene.character_id && (
                <button
                  type="button"
                  aria-label={`Remove ${p.name}`}
                  onClick={() => removeParticipant.mutate({ sceneId: scene.id, characterId: p.id })}
                >
                  <X className="size-3" />
                </button>
              )}
            </Badge>
          ))}
          {adding ? (
            <CharacterSelect
              value=""
              className="w-48"
              placeholder="Add participant"
              exclude={scene.character_ids}
              onChange={(id) => {
                if (id) addParticipant.mutate({ sceneId: scene.id, characterId: id })
                setAdding(false)
              }}
            />
          ) : (
            <Button variant="ghost" size="xs" onClick={() => setAdding(true)}>
              <UserPlus className="size-3 mr-1" /> Add participant
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

function SceneForm({ charId, initial, onDone }: { charId: string; initial?: Scene; onDone: () => void }) {
  const create = useCreateScene()
  const update = useUpdateScene()
  const [name, setName] = useState(initial?.name ?? "")
  const [desc, setDesc] = useState(initial?.description ?? "")
  const pending = create.isPending || update.isPending

  const handleSubmit = async () => {
    if (!name.trim()) return
    try {
      if (initial) {
        await update.mutateAsync({ id: initial.id, data: { name: name.trim(), description: desc } })
      } else {
        await create.mutateAsync({ character_id: charId, name: name.trim(), description: desc })
      }
      onDone()
    } catch {
      // reported by the global mutation error handler; keep the form open
    }
  }

  return (
    <div className="space-y-4">
      <Input placeholder="Scene Name *" aria-label="Scene name" value={name} onChange={(e) => setName(e.target.value)} />
      <Textarea placeholder="Description" aria-label="Scene description" value={desc} onChange={(e) => setDesc(e.target.value)} />
      {!initial && (
        <p className="text-xs text-muted-foreground">Creating a scene makes it the character's active scene.</p>
      )}
      <div className="flex gap-2">
        <Button className="min-h-11 flex-1" onClick={handleSubmit} disabled={!charId || !name.trim() || pending}>
          {initial ? "Save" : "Create"}
        </Button>
        {initial && (
          <Button variant="outline" onClick={onDone} disabled={pending}>Cancel</Button>
        )}
      </div>
    </div>
  )
}
