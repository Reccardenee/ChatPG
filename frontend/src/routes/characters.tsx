import { useRef, useState, type ReactNode } from "react"
import { Link, useNavigate, useSearch } from "@tanstack/react-router"
import {
  useCharacters,
  useCreateCharacter,
  useDeleteCharacter,
  useImportCharacter,
  useUpdateCharacter,
} from "@/lib/api/characters"
import { useVoices } from "@/lib/api/health"
import { useCreateGoal, useDeleteGoal, useGoals, useUpdateGoal } from "@/lib/api/goals"
import { useScenes } from "@/lib/api/scenes"
import { api } from "@/lib/api/client"
import { playBlob } from "@/lib/audio"
import { notify } from "@/lib/notify"
import { sliderValue } from "@/lib/utils"
import { Card } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Skeleton } from "@/components/ui/skeleton"
import { CharacterAvatar } from "@/components/character-avatar"
import { EmptyState } from "@/components/empty-state"
import { ModelStatus } from "@/components/model-status"
import { TagInput } from "@/components/tag-input"
import { useConfirm } from "@/components/confirm-dialog"
import { MessageSquare, Pencil, Plus, Trash2, Upload, Users, Volume2 } from "lucide-react"
import { DEFAULT_GUARDRAILS, type Character, type CharacterCreate, type CharacterGoal, type GoalPriority, type GuardrailsConfig } from "@/types/api"

export default function Characters() {
  const { data: chars, isLoading } = useCharacters()
  const { action } = useSearch({ from: "/characters" })
  const navigate = useNavigate({ from: "/characters" })
  const [editingCharacter, setEditingCharacter] = useState<Character>()
  const importChar = useImportCharacter()
  const fileRef = useRef<HTMLInputElement>(null)
  const setAction = (next?: "create" | "import") => void navigate({ search: { action: next }, replace: true })
  const closeEditor = () => {
    setEditingCharacter(undefined)
    setAction()
  }
  const openChat = (character: Character) => void navigate({ to: "/chat", search: { character: character.id }, replace: true })

  const handleImport = async (file: File | undefined) => {
    if (!file) return
    try {
      const created = await importChar.mutateAsync(file)
      notify.success("Character imported", created.name)
      if (action === "import") openChat(created)
    } catch {
      // reported by the global mutation error handler
    } finally {
      if (fileRef.current) fileRef.current.value = ""
    }
  }


  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">Characters</h1>
          <p className="text-sm text-muted-foreground">The cast of your world</p>
        </div>
        <div className="flex gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".json,.yaml,.yml,.md,.markdown,.pdf"
            className="hidden"
            data-testid="import-file"
            onChange={(e) => handleImport(e.target.files?.[0])}
          />
          <Button
            variant="outline"
            onClick={() => fileRef.current?.click()}
            disabled={importChar.isPending}
            title="Import a JSON, YAML, Markdown or PDF character sheet"
          >
            <Upload className="size-4" /> Import
          </Button>
          <Button onClick={() => setAction("create")}>
            <Plus className="size-4" /> Create Character
          </Button>
        </div>
      </div>

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-44 w-full rounded-xl" />)}
        </div>
      ) : chars && chars.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {chars.map((char) => (
            <CharacterCard key={char.id} char={char} onEdit={() => setEditingCharacter(char)} />
          ))}
        </div>
      ) : (
        <EmptyState
          icon={Users}
          title="No characters yet"
          description="Create your first NPC, or import a character sheet (JSON, YAML, Markdown or PDF)."
          action={
            <Button variant="outline" onClick={() => setAction("create")}>
              <Plus className="size-4" /> Create your first character
            </Button>
          }
        />
      )}

      <Sheet open={action === "import"} onOpenChange={(open) => !open && setAction()}>
        <SheetContent side="right" className="data-[side=right]:w-full data-[side=right]:sm:max-w-lg">
          <SheetHeader>
            <SheetTitle>Import a sheet</SheetTitle>
            <SheetDescription>Choose a JSON, YAML, Markdown or PDF character sheet to import and start chatting.</SheetDescription>
          </SheetHeader>
          <div className="space-y-4 px-4 pb-6">
            <Button className="min-h-11" onClick={() => fileRef.current?.click()} disabled={importChar.isPending}>
              <Upload className="size-4" /> {importChar.isPending ? "Importing…" : "Choose sheet"}
            </Button>
            <ModelStatus />
          </div>
        </SheetContent>
      </Sheet>

      <Sheet open={action === "create" || !!editingCharacter} onOpenChange={(open) => !open && closeEditor()} disablePointerDismissal>
        <SheetContent side="right" className="overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-lg">
          <SheetHeader>
            <SheetTitle className="font-serif text-xl">
              {editingCharacter ? `Edit ${editingCharacter.name}` : "Create Character"}
            </SheetTitle>
            <SheetDescription>{editingCharacter ? "Identity, persona, guardrails and voice." : "Give your character a name and a hint of who they are."}</SheetDescription>
          </SheetHeader>
          {(action === "create" || editingCharacter) && (
            <div className="px-4 pb-6">
              <CharacterForm
                key={editingCharacter?.id ?? "new"}
                initial={editingCharacter}
                onDone={closeEditor}
                onChat={openChat}
              />
            </div>
          )}
        </SheetContent>
      </Sheet>
    </div>
  )
}

function personaPreview(char: Character): string {
  const p = char.personality ?? {}
  if (typeof p.description === "string" && p.description) return p.description
  const traits = toList(p.traits)
  if (traits.length) return traits.join(", ")
  return ""
}

function CharacterCard({ char, onEdit }: { char: Character; onEdit: () => void }) {
  const deleteChar = useDeleteCharacter()
  const confirm = useConfirm()
  const preview = personaPreview(char)

  const handleDelete = async () => {
    const ok = await confirm({
      title: `Delete ${char.name}?`,
      description: "Their scenes, messages and memories are deleted too. This cannot be undone.",
      confirmLabel: "Delete",
      destructive: true,
    })
    if (ok) deleteChar.mutate(char.id)
  }

  return (
    <Card data-testid="character-card" className="gap-3 p-4 transition-shadow hover:ring-primary/30">
      <div className="flex items-start gap-3">
        <CharacterAvatar name={char.name} className="size-12 text-base" />
        <div className="min-w-0 flex-1">
          <p className="truncate font-serif text-lg font-semibold">{char.name}</p>
          <div className="mt-1 flex flex-wrap gap-1">
            {[char.race, char.character_class, char.alignment].filter(Boolean).map((tag) => (
              <Badge key={tag} variant="outline" className="text-[11px] font-normal">{tag}</Badge>
            ))}
          </div>
        </div>
      </div>
      <p className="line-clamp-2 min-h-10 text-sm text-muted-foreground">
        {preview || <span className="italic">No persona yet</span>}
      </p>
      <div className="flex items-center gap-1 border-t border-border pt-3">
        {char.voice_preset ? (
          <span className="flex min-w-0 items-center gap-1 text-xs text-muted-foreground" title={char.voice_preset}>
            <Volume2 className="size-3.5 shrink-0" />
            <span className="truncate">{char.voice_preset.split("-")[1]?.replace(/_/g, " ")}</span>
          </span>
        ) : null}
        <div className="ml-auto flex gap-1">
          <Button
            size="sm"
            variant="secondary"
            render={<Link to="/chat" search={{ character: char.id }} />}
            nativeButton={false}
          >
            <MessageSquare className="size-3.5" /> Chat
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={onEdit} aria-label={`Edit ${char.name}`}>
            <Pencil className="size-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={handleDelete}
            disabled={deleteChar.isPending}
            aria-label={`Delete ${char.name}`}
          >
            <Trash2 className="size-4 text-destructive" />
          </Button>
        </div>
      </div>
    </Card>
  )
}

// ── Form ────────────────────────────────────────────────────────────────────

function toList(value: unknown): string[] {
  if (Array.isArray(value)) return value.map(String).filter(Boolean)
  if (typeof value === "string" && value.trim()) return value.split(",").map((s) => s.trim()).filter(Boolean)
  return []
}

function asText(value: unknown): string {
  return typeof value === "string" ? value : ""
}

/** Set or remove a key, keeping every other (possibly unknown) key. */
function withField(obj: Record<string, unknown>, key: string, value: unknown): Record<string, unknown> {
  const next = { ...obj }
  const empty = value === "" || (Array.isArray(value) && value.length === 0)
  if (empty) delete next[key]
  else next[key] = value
  return next
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium">{label}</span>
      {children}
      {hint && <span className="block text-xs text-muted-foreground">{hint}</span>}
    </label>
  )
}

function CharacterForm({ onDone, onChat, initial }: { onDone: () => void; onChat: (character: Character) => void; initial?: Character }) {
  const create = useCreateCharacter()
  const update = useUpdateCharacter()
  const [name, setName] = useState(initial?.name ?? "")
  const [race, setRace] = useState(initial?.race ?? "")
  const [charClass, setCharClass] = useState(initial?.character_class ?? "")
  const [alignment, setAlignment] = useState(initial?.alignment ?? "")
  const [personality, setPersonality] = useState<Record<string, unknown>>(initial?.personality ?? {})
  const [scope, setScope] = useState<Record<string, unknown>>(initial?.scope ?? {})
  const [guardrails, setGuardrails] = useState<GuardrailsConfig>({
    ...DEFAULT_GUARDRAILS,
    ...(initial?.guardrails_config ?? {}),
  })
  const [voice, setVoice] = useState(initial?.voice_preset ?? "")
  const [speed, setSpeed] = useState(initial?.voice_speed ?? 1)
  const [voiceStyle, setVoiceStyle] = useState(initial?.voice_style ?? "")
  const [customize, setCustomize] = useState(!!initial)
  const pending = create.isPending || update.isPending

  const handleSubmit = async (chat = false) => {
    if (!name.trim()) return
    const data: CharacterCreate = {
      name: name.trim(),
      race,
      character_class: charClass,
      alignment,
      personality,
      scope,
      guardrails_config: guardrails,
      voice_preset: voice,
      voice_speed: speed,
      voice_style: voiceStyle,
    }
    try {
      const saved = initial ? await update.mutateAsync({ id: initial.id, data }) : await create.mutateAsync(data)
      if (chat) onChat(saved)
      else onDone()
    } catch {
      // reported by the global mutation error handler; keep the form open
    }
  }

  return (
    <div className="space-y-5">
      {!customize && (
        <div className="space-y-4">
          <Field label="Name">
            <Input required placeholder="Name *" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Short persona (optional)">
            <Textarea value={asText(personality.description)} onChange={(e) => setPersonality(withField(personality, "description", e.target.value))} placeholder="A quiet innkeeper who hears everything" rows={3} />
          </Field>
          <Button className="min-h-11" variant="outline" onClick={() => setCustomize(true)}>Customize</Button>
        </div>
      )}
      {customize && <Tabs defaultValue="basics">
        <TabsList className="h-auto min-h-8 w-full flex-wrap">
          <TabsTrigger value="basics">Basics</TabsTrigger>
          <TabsTrigger value="persona">Persona</TabsTrigger>
          <TabsTrigger value="guardrails">Guardrails</TabsTrigger>
          <TabsTrigger value="goals">Goals</TabsTrigger>
          <TabsTrigger value="voice">Voice</TabsTrigger>
        </TabsList>

        <TabsContent value="basics" className="mt-4 space-y-4">
          <Field label="Name">
            <Input placeholder="Name *" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Race">
              <Input placeholder="Race" value={race} onChange={(e) => setRace(e.target.value)} />
            </Field>
            <Field label="Class">
              <Input placeholder="Class" value={charClass} onChange={(e) => setCharClass(e.target.value)} />
            </Field>
          </div>
          <Field label="Alignment">
            <Input placeholder="Alignment" value={alignment} onChange={(e) => setAlignment(e.target.value)} />
          </Field>
        </TabsContent>

        <TabsContent value="persona" className="mt-4 space-y-4">
          <PersonaEditor personality={personality} scope={scope} onPersonality={setPersonality} onScope={setScope} />
        </TabsContent>

        <TabsContent value="guardrails" className="mt-4">
          <GuardrailsEditor value={guardrails} onChange={setGuardrails} />
        </TabsContent>

        <TabsContent value="goals" className="mt-4">
          {initial ? (
            <GoalEditor characterId={initial.id} />
          ) : (
            <p className="text-sm text-muted-foreground">
              Create the character first, then add private and scene goals.
            </p>
          )}
        </TabsContent>

        <TabsContent value="voice" className="mt-4">
          <VoiceEditor
            voice={voice}
            speed={speed}
            style={voiceStyle}
            onVoice={setVoice}
            onSpeed={setSpeed}
            onStyle={setVoiceStyle}
          />
        </TabsContent>
      </Tabs>}

      <div className="flex flex-wrap gap-2">
        {!initial && <Button className="min-h-11 flex-1" onClick={() => void handleSubmit(true)} disabled={!name.trim() || pending}>Create &amp; chat</Button>}
        {(initial || customize) && <Button className="min-h-11 flex-1" variant={initial ? "default" : "outline"} onClick={() => void handleSubmit()} disabled={!name.trim() || pending}>
          {initial ? "Save Changes" : "Create"}
        </Button>}
        <Button variant="outline" onClick={onDone} disabled={pending}>Cancel</Button>
      </div>
      {!initial && <ModelStatus />}
    </div>
  )
}

function PersonaEditor({
  personality,
  scope,
  onPersonality,
  onScope,
}: {
  personality: Record<string, unknown>
  scope: Record<string, unknown>
  onPersonality: (v: Record<string, unknown>) => void
  onScope: (v: Record<string, unknown>) => void
}) {
  return (
    <>
      <Field label="Traits" hint="Press Enter after each trait.">
        <TagInput
          ariaLabel="Add trait"
          placeholder="brave, stubborn, curious…"
          value={toList(personality.traits)}
          onChange={(v) => onPersonality(withField(personality, "traits", v))}
        />
      </Field>
      <Field label="Description">
        <Textarea
          placeholder="Who they are, what they want, what they hide."
          value={asText(personality.description)}
          onChange={(e) => onPersonality(withField(personality, "description", e.target.value))}
        />
      </Field>
      <Field label="Way of speaking">
        <Input
          placeholder="curt and military, flowery, thick northern accent…"
          value={asText(personality.speech)}
          onChange={(e) => onPersonality(withField(personality, "speech", e.target.value))}
        />
      </Field>
      <Field label="World / setting" hint="Used by the guardrails to spot out-of-scope topics.">
        <Input
          placeholder="high fantasy, cyberpunk, 1920s Arkham…"
          value={asText(scope.world_type)}
          onChange={(e) => onScope(withField(scope, "world_type", e.target.value))}
        />
      </Field>
      <Field label="Knows about">
        <TagInput
          ariaLabel="Add topic"
          placeholder="the city watch, local gossip…"
          value={toList(scope.knowledge_focus)}
          onChange={(v) => onScope(withField(scope, "knowledge_focus", v))}
        />
      </Field>
      <AdvancedJson label="Personality" value={personality} onChange={onPersonality} />
      <AdvancedJson label="Scope" value={scope} onChange={onScope} />
    </>
  )
}

/** Raw JSON editing for keys the structured fields don't cover. */
function AdvancedJson({
  label,
  value,
  onChange,
}: {
  label: string
  value: Record<string, unknown>
  onChange: (v: Record<string, unknown>) => void
}) {
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState("")
  const shown = text ?? JSON.stringify(value, null, 2)

  const apply = () => {
    if (text === null) return
    try {
      const parsed: unknown = text.trim() ? JSON.parse(text) : {}
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("must be a JSON object")
      onChange(parsed as Record<string, unknown>)
      setText(null)
      setError("")
    } catch (err) {
      setError(`${label}: ${err instanceof Error ? err.message : "invalid JSON"}`)
    }
  }

  return (
    <details className="rounded-lg border border-border px-3 py-2 text-xs">
      <summary className="cursor-pointer text-muted-foreground">Advanced: {label.toLowerCase()} as JSON</summary>
      <Textarea
        className="mt-2 min-h-24 font-mono text-xs"
        aria-label={`${label} JSON`}
        value={shown}
        onChange={(e) => setText(e.target.value)}
        onBlur={apply}
      />
      {error && <p className="mt-1 text-destructive">{error}</p>}
    </details>
  )
}

type BoolKey = {
  [K in keyof GuardrailsConfig]: GuardrailsConfig[K] extends boolean ? K : never
}[keyof GuardrailsConfig]

const TOGGLES: { key: BoolKey; label: string; hint: string }[] = [
  { key: "enabled", label: "Guardrails enabled", hint: "Classify player messages and check replies." },
  { key: "ooc_allowed", label: "Allow out-of-character questions", hint: "Otherwise they get an in-character deflection." },
  { key: "block_out_of_scope", label: "Block out-of-scope topics", hint: "Things outside the character's world." },
  { key: "block_meta_gaming", label: "Block meta-gaming", hint: "Knowledge the character couldn't have." },
  { key: "convincing_enabled", label: "Evaluate convincing attempts", hint: "The character can be persuaded, or not." },
  { key: "dm_override", label: "Allow DM commands", hint: "/say, /act, /narrate, /inject…" },
  { key: "log_violations", label: "Log violations", hint: "Write guardrail decisions to the backend log." },
]

function GuardrailsEditor({ value, onChange }: { value: GuardrailsConfig; onChange: (v: GuardrailsConfig) => void }) {
  const set = <K extends keyof GuardrailsConfig>(key: K, v: GuardrailsConfig[K]) => onChange({ ...value, [key]: v })
  const difficulties = [
    { value: "easy", label: "Easy to convince" },
    { value: "medium", label: "Reasonably skeptical" },
    { value: "hard", label: "Hard to convince" },
  ]

  return (
    <div className="space-y-4 text-sm">
      <div className="space-y-3">
        {TOGGLES.map(({ key, label, hint }) => (
          <label key={key} className="flex items-start justify-between gap-4">
            <span>
              <span className="block font-medium">{label}</span>
              <span className="block text-xs text-muted-foreground">{hint}</span>
            </span>
            <Switch
              checked={value[key]}
              onCheckedChange={(checked) => set(key, checked)}
              disabled={key !== "enabled" && !value.enabled}
              aria-label={label}
            />
          </label>
        ))}
      </div>
      <div>
        <p className="mb-2 text-xs font-medium">
          Strictness: {value.strictness} <span className="text-muted-foreground">(1 lenient · 5 strict)</span>
        </p>
        <Slider
          value={[value.strictness]}
          onValueChange={(v) => set("strictness", sliderValue(v, 3))}
          min={1}
          max={5}
          step={1}
          disabled={!value.enabled}
        />
      </div>
      <Field label="Convincing difficulty">
        <Select
          value={value.convincing_difficulty}
          onValueChange={(v) => v && set("convincing_difficulty", v as GuardrailsConfig["convincing_difficulty"])}
          items={difficulties}
        >
          <SelectTrigger className="w-56" aria-label="Convincing difficulty">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {difficulties.map((d) => (
              <SelectItem key={d.value} value={d.value}>{d.label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
      <Field label="Custom scope rules" hint="Extra rules for the classifier, e.g. “Never discuss the moon”.">
        <TagInput
          ariaLabel="Add rule"
          placeholder="Add a rule and press Enter"
          value={value.custom_scope_rules}
          onChange={(v) => set("custom_scope_rules", v)}
        />
      </Field>
    </div>
  )
}

const GOAL_PRIORITY_ITEMS = [
  { value: "low", label: "Low" },
  { value: "normal", label: "Normal" },
  { value: "high", label: "High" },
]

function GoalEditor({ characterId }: { characterId: string }) {
  const { data: goals, isLoading } = useGoals(characterId)
  const { data: scenes } = useScenes(characterId)
  const create = useCreateGoal(characterId)
  const update = useUpdateGoal(characterId)
  const remove = useDeleteGoal(characterId)
  const [text, setText] = useState("")
  const [priority, setPriority] = useState<GoalPriority>("normal")
  const [secret, setSecret] = useState(true)
  const [sceneId, setSceneId] = useState("")
  const pending = create.isPending || update.isPending || remove.isPending

  const sceneNames = new Map(
    (scenes ?? []).map((scene) => [scene.id, scene.name || "Untitled scene"])
  )
  const sceneItems = [
    { value: null, label: "Persistent (all scenes)" },
    ...(scenes ?? []).map((scene) => ({
      value: scene.id,
      label: scene.name || "Untitled scene",
    })),
  ]

  const add = async () => {
    const goal = text.trim()
    if (!goal) return
    try {
      await create.mutateAsync({
        text: goal,
        priority,
        secret,
        scene_id: sceneId || null,
      })
      setText("")
    } catch {
      // reported by the global mutation error handler
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-muted-foreground">
        Goals save immediately. Private goals shape what the character notices and
        does, but are never stated outright.
      </p>

      <div className="space-y-3 rounded-lg border p-3">
        <Input
          placeholder="e.g. Find the stolen ledger"
          aria-label="Goal"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="grid grid-cols-2 gap-2">
          <Select
            value={priority}
            onValueChange={(v) => setPriority((v as GoalPriority) ?? "normal")}
            items={GOAL_PRIORITY_ITEMS}
          >
            <SelectTrigger className="w-full" aria-label="Goal priority">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {GOAL_PRIORITY_ITEMS.map((item) => (
                <SelectItem key={item.value} value={item.value}>{item.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select
            value={sceneId || null}
            onValueChange={(v) => setSceneId((v as string | null) ?? "")}
            items={sceneItems}
          >
            <SelectTrigger className="w-full" aria-label="Goal scope">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {sceneItems.map((item) => (
                <SelectItem key={item.value ?? "persistent"} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <label className="flex items-center justify-between gap-3 text-xs">
          <span>Private (never say it outright)</span>
          <Switch checked={secret} onCheckedChange={setSecret} aria-label="Private goal" />
        </label>
        <Button
          size="sm"
          onClick={add}
          disabled={!text.trim() || pending}
        >
          <Plus className="size-3.5" /> Add goal
        </Button>
      </div>

      {isLoading ? (
        <Skeleton className="h-16 w-full" />
      ) : !goals?.length ? (
        <p className="text-sm text-muted-foreground">No goals yet.</p>
      ) : (
        <ul className="space-y-2">
          {goals.map((goal) => (
            <GoalRow
              key={goal.id}
              goal={goal}
              sceneName={goal.scene_id ? sceneNames.get(goal.scene_id) ?? "Scene" : "Persistent"}
              pending={pending}
              onToggle={() =>
                update.mutate({
                  id: goal.id,
                  data: { status: goal.status === "active" ? "achieved" : "active" },
                })
              }
              onDelete={() => remove.mutate(goal.id)}
            />
          ))}
        </ul>
      )}
    </div>
  )
}

function GoalRow({
  goal,
  sceneName,
  pending,
  onToggle,
  onDelete,
}: {
  goal: CharacterGoal
  sceneName: string
  pending: boolean
  onToggle: () => void
  onDelete: () => void
}) {
  const active = goal.status === "active"
  return (
    <li className="flex items-start gap-2 rounded-lg border p-2.5">
      <div className="min-w-0 flex-1 space-y-1">
        <p className={active ? "text-sm" : "text-sm text-muted-foreground line-through"}>
          {goal.text}
        </p>
        <div className="flex flex-wrap gap-1">
          <Badge variant="outline" className="text-[10px]">{sceneName}</Badge>
          <Badge variant="secondary" className="text-[10px]">{goal.priority}</Badge>
          {goal.secret && <Badge variant="outline" className="text-[10px]">private</Badge>}
          {!active && <Badge variant="outline" className="text-[10px]">{goal.status}</Badge>}
        </div>
      </div>
      <Button variant="ghost" size="sm" onClick={onToggle} disabled={pending}>
        {active ? "Done" : "Reopen"}
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={onDelete}
        disabled={pending}
        aria-label={`Delete goal ${goal.text}`}
      >
        <Trash2 className="size-3.5 text-destructive" />
      </Button>
    </li>
  )
}

const VOICE_STYLE_ITEMS = [
  { value: null, label: "Neutral" },
  { value: "whisper", label: "Whisper" },
  { value: "soft", label: "Soft" },
  { value: "loud", label: "Loud" },
  { value: "excited", label: "Excited" },
  { value: "angry", label: "Angry" },
  { value: "sad", label: "Sad" },
  { value: "calm", label: "Calm" },
]

function VoiceEditor({
  voice,
  speed,
  style,
  onVoice,
  onSpeed,
  onStyle,
}: {
  voice: string
  speed: number
  style: string
  onVoice: (v: string) => void
  onSpeed: (v: number) => void
  onStyle: (v: string) => void
}) {
  const { data, isError } = useVoices()
  const [previewing, setPreviewing] = useState(false)
  const voices = data?.voices ?? []
  const installed = new Set(data?.installed ?? [])
  const items = [
    { value: null, label: "Default voice" },
    ...voices.map((v) => ({ value: v, label: installed.has(v) ? v : `${v} (downloads on first use)` })),
  ]

  const preview = async () => {
    setPreviewing(true)
    try {
      const blob = await api.tts(
        "Well met, traveler. What brings you here?",
        voice,
        speed,
        style
      )
      playBlob(blob, () => setPreviewing(false))
    } catch (err) {
      notify.error("Voice preview failed", err)
      setPreviewing(false)
    }
  }

  return (
    <div className="space-y-4">
      {isError && <p className="text-xs text-destructive">Could not load the voice list.</p>}
      <Field label="Voice">
        <Select value={voice || null} onValueChange={(v) => onVoice((v as string | null) ?? "")} items={items}>
          <SelectTrigger className="w-full" aria-label="Voice">
            <SelectValue placeholder="Default voice" />
          </SelectTrigger>
          <SelectContent>
            {items.map((item) => (
              <SelectItem key={item.value ?? "default"} value={item.value}>{item.label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
      <Field label="Style">
        <Select
          value={style || null}
          onValueChange={(v) => onStyle((v as string | null) ?? "")}
          items={VOICE_STYLE_ITEMS}
        >
          <SelectTrigger className="w-full" aria-label="Voice style">
            <SelectValue placeholder="Neutral" />
          </SelectTrigger>
          <SelectContent>
            {VOICE_STYLE_ITEMS.map((item) => (
              <SelectItem key={item.value ?? "neutral"} value={item.value}>{item.label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
      <p className="text-xs text-muted-foreground">
        Style adjusts rate, volume and expression. Inline tags such as [whisper] or
        [angry] in the reply override it for the tagged segment.
      </p>
      <div>
        <p className="mb-2 text-xs font-medium">Speed: {speed.toFixed(2)}×</p>
        <Slider value={[speed]} onValueChange={(v) => onSpeed(sliderValue(v, 1))} min={0.5} max={2} step={0.05} />
      </div>
      <Button variant="outline" size="sm" onClick={preview} disabled={previewing}>
        <Volume2 className="size-3.5" /> {previewing ? "Playing…" : "Preview voice"}
      </Button>
    </div>
  )
}
