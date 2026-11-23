import { useEffect, useState } from "react"
import { useCreateMemory, useDeleteMemory, useMemories, useUpdateMemory } from "@/lib/api/memories"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Badge } from "@/components/ui/badge"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { Skeleton } from "@/components/ui/skeleton"
import { CharacterSelect } from "@/components/character-select"
import { EmptyState } from "@/components/empty-state"
import { useConfirm } from "@/components/confirm-dialog"
import { sliderValue } from "@/lib/utils"
import { BookOpen, Brain, Footprints, Pencil, Plus, ScrollText, Search, Trash2, Users } from "lucide-react"
import type { MemoryEntry, MemoryType } from "@/types/api"

const PAGE_SIZE = 200

const TYPE_ICONS: Record<string, typeof ScrollText> = {
  episodic: BookOpen,
  semantic: ScrollText,
  procedural: Footprints,
}

const TYPE_OPTIONS: { value: MemoryType; label: string }[] = [
  { value: "episodic", label: "Episodic" },
  { value: "semantic", label: "Semantic" },
  { value: "procedural", label: "Procedural" },
]

function useDebounced<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delayMs)
    return () => clearTimeout(id)
  }, [value, delayMs])
  return debounced
}

export default function Memories() {
  const [charId, setCharId] = useState("")
  const [typeFilter, setTypeFilter] = useState("")
  const [search, setSearch] = useState("")
  const [editing, setEditing] = useState<string | null>(null)
  const [showCreate, setShowCreate] = useState(false)
  const q = useDebounced(search.trim(), 300)
  const { data: memories, isLoading, isFetching } = useMemories(charId || undefined, {
    memoryType: typeFilter || undefined,
    q: q || undefined,
    limit: PAGE_SIZE,
  })

  const filterItems = [{ value: null, label: "All Types" }, ...TYPE_OPTIONS]

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h1 className="text-3xl font-bold">Memories</h1>
          <p className="text-muted-foreground text-sm">View, edit, and manage character memories</p>
        </div>
        <Dialog open={showCreate} onOpenChange={setShowCreate}>
          <DialogTrigger disabled={!charId} render={<Button />}>
            <Plus className="size-4 mr-2" /> Add Memory
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Add Memory</DialogTitle>
            </DialogHeader>
            {charId && <MemoryForm characterId={charId} onDone={() => setShowCreate(false)} />}
          </DialogContent>
        </Dialog>
      </div>

      <CharacterSelect
        value={charId}
        onChange={(id) => {
          setCharId(id)
          setEditing(null)
        }}
      />

      {charId && (
        <div className="flex gap-3">
          <Select value={typeFilter || null} onValueChange={(v) => setTypeFilter((v as string | null) ?? "")} items={filterItems}>
            <SelectTrigger className="w-40" aria-label="Memory type">
              <SelectValue placeholder="All Types" />
            </SelectTrigger>
            <SelectContent>
              {filterItems.map((t) => (
                <SelectItem key={t.value ?? "all"} value={t.value}>{t.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <div className="relative flex-1">
            <Search className="size-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Search memories..."
              aria-label="Search memories"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
        </div>
      )}

      {!charId ? (
        <EmptyState icon={Users} title="Select a character to view their memories" description="Memories are extracted from conversations and recalled when they become relevant." />
      ) : isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : memories && memories.length > 0 ? (
        <div className={`space-y-3 ${isFetching ? "opacity-70" : ""}`}>
          <p className="text-sm text-muted-foreground">
            {memories.length === PAGE_SIZE ? `Showing the ${PAGE_SIZE} most important memories` : `${memories.length} memories`}
          </p>
          {memories.map((mem) =>
            editing === mem.id ? (
              <Card key={mem.id}>
                <CardContent className="p-4">
                  <MemoryForm characterId={charId} initial={mem} onDone={() => setEditing(null)} />
                </CardContent>
              </Card>
            ) : (
              <MemoryCard key={mem.id} memory={mem} onEdit={() => setEditing(mem.id)} />
            )
          )}
        </div>
      ) : (
        <EmptyState
          icon={Brain}
          title={q || typeFilter ? "No memories match the filters." : "No memories yet. Have a conversation first!"}
          description={q || typeFilter ? undefined : "Or add one by hand: facts the character should know, events they lived through."}
        />
      )}
    </div>
  )
}

function MemoryCard({ memory, onEdit }: { memory: MemoryEntry; onEdit: () => void }) {
  const del = useDeleteMemory()
  const pct = memory.importance * 100
  const confirm = useConfirm()
  const TypeIcon = TYPE_ICONS[memory.memory_type] ?? ScrollText

  const handleDelete = async () => {
    const ok = await confirm({ title: "Delete this memory?", description: memory.summary, confirmLabel: "Delete", destructive: true })
    if (ok) del.mutate(memory.id)
  }

  return (
    <Card data-testid="memory-card" className="py-0">
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="gap-1 text-xs capitalize">
                <TypeIcon className="size-3 text-gold" /> {memory.memory_type}
              </Badge>
              {memory.secret && (
                <Badge variant="outline" className="text-[10px]">private</Badge>
              )}
              <span className="font-medium text-sm">{memory.summary}</span>
            </div>
            {memory.content && (
              <p className="text-sm text-muted-foreground mt-1 line-clamp-2">{memory.content}</p>
            )}
            <div className="mt-2 flex items-center gap-2">
              <div className="h-1.5 rounded-full bg-muted flex-1 max-w-40">
                <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%`, opacity: 0.35 + memory.importance * 0.65 }} />
              </div>
              <span className="text-xs text-muted-foreground">{memory.importance.toFixed(2)}</span>
            </div>
          </div>
          <div className="flex gap-1 shrink-0">
            <Button variant="ghost" size="icon" className="size-7" onClick={onEdit} aria-label="Edit memory">
              <Pencil className="size-3" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="size-7"
              onClick={handleDelete}
              disabled={del.isPending}
              aria-label="Delete memory"
            >
              <Trash2 className="size-3 text-destructive" />
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function MemoryForm({
  characterId,
  initial,
  onDone,
}: {
  characterId: string
  initial?: MemoryEntry
  onDone: () => void
}) {
  const create = useCreateMemory()
  const update = useUpdateMemory()
  const [summary, setSummary] = useState(initial?.summary ?? "")
  const [content, setContent] = useState(initial?.content ?? "")
  const [importance, setImportance] = useState(initial?.importance ?? 0.5)
  const [memType, setMemType] = useState<MemoryType>(initial?.memory_type ?? "semantic")
  const [secret, setSecret] = useState(initial?.secret ?? false)
  const pending = create.isPending || update.isPending

  const handleSave = async () => {
    if (!summary.trim()) return
    const data = { summary: summary.trim(), content, importance, memory_type: memType, secret }
    try {
      if (initial) await update.mutateAsync({ id: initial.id, data })
      else await create.mutateAsync({ characterId, data })
      onDone()
    } catch {
      // reported by the global mutation error handler; keep the form open
    }
  }

  return (
    <div className="space-y-3">
      <Input value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Summary *" aria-label="Summary" />
      <Textarea value={content} onChange={(e) => setContent(e.target.value)} placeholder="Content" aria-label="Content" />
      <div className="flex items-center gap-4">
        <div className="flex-1">
          <p className="text-xs text-muted-foreground mb-1">Importance: {importance.toFixed(2)}</p>
          <Slider
            value={[importance]}
            onValueChange={(v) => setImportance(sliderValue(v, importance))}
            min={0}
            max={1}
            step={0.05}
          />
        </div>
        <Select value={memType} onValueChange={(v) => v && setMemType(v as MemoryType)} items={TYPE_OPTIONS}>
          <SelectTrigger className="w-32" aria-label="Type">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {TYPE_OPTIONS.map((t) => (
              <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <label className="flex items-center justify-between gap-3 text-xs">
        <span>Private (known, not revealed to the player)</span>
        <Switch checked={secret} onCheckedChange={setSecret} aria-label="Private memory" />
      </label>
      <div className="flex gap-2">
        <Button onClick={handleSave} disabled={!summary.trim() || pending}>Save</Button>
        <Button variant="outline" onClick={onDone} disabled={pending}>Cancel</Button>
      </div>
    </div>
  )
}
