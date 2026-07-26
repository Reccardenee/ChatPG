import { useState } from "react"
import { useCharacters, useCreateCharacter, useUpdateCharacter, useDeleteCharacter } from "@/lib/api/characters"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { Plus, Pencil, Trash2 } from "lucide-react"
import type { Character } from "@/types/api"

export default function Characters() {
  const { data: chars, isLoading } = useCharacters()
  const [editing, setEditing] = useState<string | null>(null)
  const [showCreate, setShowCreate] = useState(false)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Characters</h1>
          <p className="text-muted-foreground text-sm">Manage your roleplay characters</p>
        </div>
        <Dialog open={showCreate} onOpenChange={setShowCreate}>
          <DialogTrigger>
            <Button>
              <Plus className="size-4 mr-2" /> Create Character
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Create Character</DialogTitle>
            </DialogHeader>
            <CharacterForm onDone={() => setShowCreate(false)} />
          </DialogContent>
        </Dialog>
      </div>

      {isLoading ? (
        <div className="grid gap-4">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : chars && chars.length > 0 ? (
        <div className="grid gap-4">
          {chars.map((char) => (
            <CharacterCard
              key={char.id}
              char={char}
              isEditing={editing === char.id}
              onEdit={() => setEditing(editing === char.id ? null : char.id)}
            />
          ))}
        </div>
      ) : (
        <p className="text-muted-foreground">No characters yet. Create one!</p>
      )}
    </div>
  )
}

function CharacterCard({ char, isEditing, onEdit }: { char: Character; isEditing: boolean; onEdit: () => void }) {
  const deleteChar = useDeleteCharacter()
  const hash = char.name.split("").reduce((a, c) => a + c.charCodeAt(0), 0)
  const hue = hash % 360

  if (isEditing) {
    return <CharacterEditForm char={char} onDone={onEdit} />
  }

  return (
    <Card>
      <CardContent className="p-4 flex items-center gap-4">
        <div
          className="size-12 rounded-full flex items-center justify-center text-white font-bold shrink-0"
          style={{ backgroundColor: `hsl(${hue}, 60%, 50%)` }}
        >
          {char.name[0]?.toUpperCase() ?? "?"}
        </div>
        <div className="flex-1 min-w-0">
          <p className="font-medium">{char.name}</p>
          <p className="text-sm text-muted-foreground">
            {[char.race, char.character_class, char.alignment].filter(Boolean).join(" \u00B7 ") || "No details"}
          </p>
        </div>
        <div className="flex gap-2 shrink-0">
          <Button variant="ghost" size="icon" onClick={onEdit} aria-label="Edit">
            <Pencil className="size-4" />
          </Button>
          <Button variant="ghost" size="icon" onClick={() => deleteChar.mutate(char.id)} aria-label="Delete">
            <Trash2 className="size-4 text-destructive" />
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function CharacterForm({ onDone, initial }: { onDone: () => void; initial?: Character }) {
  const create = useCreateCharacter()
  const update = useUpdateCharacter()
  const [name, setName] = useState(initial?.name ?? "")
  const [race, setRace] = useState(initial?.race ?? "")
  const [charClass, setCharClass] = useState(initial?.character_class ?? "")
  const [alignment, setAlignment] = useState(initial?.alignment ?? "")

  const handleSubmit = async () => {
    if (!name.trim()) return
    if (initial) {
      await update.mutateAsync({ id: initial.id, data: { name, race, character_class: charClass, alignment } })
    } else {
      await create.mutateAsync({ name, race, character_class: charClass, alignment })
    }
    onDone()
  }

  return (
    <div className="space-y-4">
      <Input placeholder="Name *" value={name} onChange={(e) => setName(e.target.value)} />
      <div className="grid grid-cols-2 gap-3">
        <Input placeholder="Race" value={race} onChange={(e) => setRace(e.target.value)} />
        <Input placeholder="Class" value={charClass} onChange={(e) => setCharClass(e.target.value)} />
      </div>
      <Input placeholder="Alignment" value={alignment} onChange={(e) => setAlignment(e.target.value)} />
      <Button className="w-full" onClick={handleSubmit} disabled={!name.trim() || create.isPending || update.isPending}>
        {initial ? "Save Changes" : "Create"}
      </Button>
    </div>
  )
}

function CharacterEditForm({ char, onDone }: { char: Character; onDone: () => void }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Edit {char.name}</CardTitle>
      </CardHeader>
      <CardContent>
        <CharacterForm initial={char} onDone={onDone} />
      </CardContent>
    </Card>
  )
}
