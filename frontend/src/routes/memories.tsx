import { useState } from "react"
import { useCharacters } from "@/lib/api/characters"
import { useMemories, useUpdateMemory, useDeleteMemory } from "@/lib/api/memories"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Badge } from "@/components/ui/badge"
import { Slider } from "@/components/ui/slider"
import { Skeleton } from "@/components/ui/skeleton"
import { Search, Pencil, Trash2 } from "lucide-react"
import type { MemoryEntry } from "@/types/api"

export default function Memories() {
  const { data: chars } = useCharacters()
  const [charId, setCharId] = useState("")
  const [typeFilter, setTypeFilter] = useState("")
  const [search, setSearch] = useState("")
  const { data: memories, isLoading } = useMemories(charId || undefined, typeFilter || undefined)
  const [editing, setEditing] = useState<string | null>(null)

  const filtered = memories?.filter((m) => {
    if (!search) return true
    const q = search.toLowerCase()
    return m.summary.toLowerCase().includes(q) || m.content.toLowerCase().includes(q)
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Memories</h1>
        <p className="text-muted-foreground text-sm">View, edit, and manage character memories</p>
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

      {charId && (
        <div className="flex gap-3">
          <Select value={typeFilter} onValueChange={(v) => setTypeFilter(v || "")}>
            <SelectTrigger className="w-40">
              <SelectValue placeholder="All Types" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="">All Types</SelectItem>
              <SelectItem value="episodic">Episodic</SelectItem>
              <SelectItem value="semantic">Semantic</SelectItem>
              <SelectItem value="procedural">Procedural</SelectItem>
            </SelectContent>
          </Select>
          <div className="relative flex-1">
            <Search className="size-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Search memories..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
        </div>
      )}

      {!charId ? (
        <p className="text-muted-foreground">Select a character to view their memories</p>
      ) : isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : filtered && filtered.length > 0 ? (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">{filtered.length} memories</p>
          {filtered.map((mem) => (
            editing === mem.id ? (
              <MemoryEditForm key={mem.id} memory={mem} onDone={() => setEditing(null)} />
            ) : (
              <MemoryCard key={mem.id} memory={mem} onEdit={() => setEditing(mem.id)} />
            )
          ))}
        </div>
      ) : (
        <p className="text-muted-foreground">No memories yet. Have a conversation first!</p>
      )}
    </div>
  )
}

function MemoryCard({ memory, onEdit }: { memory: MemoryEntry; onEdit: () => void }) {
  const del = useDeleteMemory()
  const pct = memory.importance * 100
  const barColor = pct > 70 ? "bg-red-500" : pct > 40 ? "bg-amber-500" : "bg-gray-500"

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="text-xs">{memory.memory_type.slice(0, 4)}</Badge>
              <span className="font-medium text-sm">{memory.summary}</span>
            </div>
            {memory.content && (
              <p className="text-sm text-muted-foreground mt-1 line-clamp-2">{memory.content}</p>
            )}
            <div className="mt-2 flex items-center gap-2">
              <div className="h-1.5 rounded-full bg-muted flex-1 max-w-40">
                <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
              </div>
              <span className="text-xs text-muted-foreground">{memory.importance.toFixed(2)}</span>
            </div>
          </div>
          <div className="flex gap-1 shrink-0">
            <Button variant="ghost" size="icon" className="size-7" onClick={onEdit}>
              <Pencil className="size-3" />
            </Button>
            <Button variant="ghost" size="icon" className="size-7" onClick={() => del.mutate(memory.id)}>
              <Trash2 className="size-3 text-destructive" />
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function MemoryEditForm({ memory, onDone }: { memory: MemoryEntry; onDone: () => void }) {
  const update = useUpdateMemory()
  const [summary, setSummary] = useState(memory.summary)
  const [content, setContent] = useState(memory.content)
  const [importance, setImportance] = useState(memory.importance)
  const [memType, setMemType] = useState(memory.memory_type)

  const handleSave = async () => {
    await update.mutateAsync({
      id: memory.id,
      data: { summary, content, importance, memory_type: memType },
    })
    onDone()
  }

  return (
    <Card>
      <CardContent className="p-4 space-y-3">
        <Input value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Summary" />
        <Textarea value={content} onChange={(e) => setContent(e.target.value)} placeholder="Content" />
        <div className="flex items-center gap-4">
          <div className="flex-1">
            <p className="text-xs text-muted-foreground mb-1">Importance: {importance.toFixed(2)}</p>
            <Slider value={[importance]} onValueChange={(v) => {
              const val = Array.isArray(v) ? v[0] : v
              setImportance(val ?? importance)
            }} min={0} max={1} step={0.05} />
          </div>
          <Select value={memType} onValueChange={(v) => setMemType(v as MemoryEntry["memory_type"])}>
            <SelectTrigger className="w-32">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="episodic">Episodic</SelectItem>
              <SelectItem value="semantic">Semantic</SelectItem>
              <SelectItem value="procedural">Procedural</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="flex gap-2">
          <Button onClick={handleSave} disabled={update.isPending}>Save</Button>
          <Button variant="outline" onClick={onDone}>Cancel</Button>
        </div>
      </CardContent>
    </Card>
  )
}
