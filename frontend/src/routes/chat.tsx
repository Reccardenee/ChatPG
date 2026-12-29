import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react"
import { Link, useNavigate, useSearch } from "@tanstack/react-router"
import { useCharacters } from "@/lib/api/characters"
import { useSceneCharacters, useScenes, useStartScene } from "@/lib/api/scenes"
import { useAfterChat, useMessages } from "@/lib/api/chat"
import { useMemories } from "@/lib/api/memories"
import { useProviders } from "@/lib/api/health"
import { api } from "@/lib/api/client"
import { playPcmStream, stopAudio, useRecorder } from "@/lib/audio"
import { matchCommands } from "@/lib/dm-commands"
import { errorText, notify } from "@/lib/notify"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { Input } from "@/components/ui/input"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { CharacterSelect } from "@/components/character-select"
import { CharacterAvatar } from "@/components/character-avatar"
import { EmptyState } from "@/components/empty-state"
import { ModelStatus } from "@/components/model-status"
import { RichText } from "@/components/rich-text"
import {
  AlertTriangle, ArrowDown, Brain, Copy, Loader2, Map as MapIcon, MessageSquare, Mic, MicOff, RefreshCw, RotateCcw, Send,
  SlidersHorizontal, Square, Users, Volume2, X,
} from "lucide-react"
import type { Character, ChatResponse, MemoryEntry, Message } from "@/types/api"

type DisplayRole = "user" | "assistant" | "narrator" | "dm" | "system"

interface DisplayMessage {
  id: string
  role: DisplayRole
  content: string
  name?: string
  characterId?: string | null
  /** Why the speaker selector chose this NPC in a group scene. */
  speakerReason?: string
  emotion?: string
  intent?: string
  /** A guardrail answered instead of the character. */
  guardrailBlocked?: boolean
  error?: boolean
  failedReply?: string
  streaming?: boolean
  at?: string
}

// Commands whose reply is feedback for the DM, not part of the story.
const SYSTEM_COMMANDS = new Set(["help", "error", "inject", "strictness", "character", "scene"])
const LAST_CHARACTER_KEY = "chatpg.lastCharacter"

const sessionKey = (charId: string, sceneId: string) => `chatpg.session.${charId}.${sceneId || "none"}`

function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeStorage(key: string, value: string | null) {
  try {
    if (value) localStorage.setItem(key, value)
    else localStorage.removeItem(key)
  } catch {
    // storage unavailable: the conversation simply won't be restored
  }
}

let localId = 0
const nextId = () => `local-${++localId}`
const now = () => new Date().toISOString()

function fromHistory(m: Message, byId: Map<string, Character>): DisplayMessage {
  const role: DisplayRole =
    m.role === "user" || m.role === "assistant" || m.role === "narrator" || m.role === "dm" ? m.role : "system"
  return {
    id: m.id,
    role,
    content: m.content,
    characterId: m.character_id,
    name: role === "assistant" ? byId.get(m.character_id ?? "")?.name : undefined,
    at: m.created_at,
  }
}

function fromResponse(res: ChatResponse): DisplayMessage {
  const command = res.command_type
  const base = { id: nextId(), content: res.message, at: now() }
  if (command === "narrate") return { ...base, role: "narrator" }
  if (command === "ooc") return { ...base, role: "dm" }
  if (command && SYSTEM_COMMANDS.has(command)) return { ...base, role: "system", error: command === "error" }
  return {
    ...base,
    role: "assistant",
    name: res.character_name ?? undefined,
    characterId: res.character_id,
    speakerReason:
      res.speaker_reason && res.speaker_reason !== "single candidate" ? res.speaker_reason : undefined,
    emotion: res.emotion,
    intent: res.intent,
    guardrailBlocked: res.guardrail_blocked,
  }
}

const isDesktop = () => typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches

export default function Chat() {
  const search = useSearch({ from: "/chat" })
  const navigate = useNavigate({ from: "/chat" })
  const { data: chars } = useCharacters()
  const { data: providers } = useProviders()
  const afterChat = useAfterChat()

  const initialChar = search.character ?? readStorage(LAST_CHARACTER_KEY) ?? ""
  const initialScene = search.character ? search.scene ?? "" : ""
  const [charId, setCharId] = useState(initialChar)
  const [sceneId, setSceneId] = useState(initialScene)
  const [sessionId, setSessionId] = useState<string | null>(
    () => search.session ?? (initialChar ? readStorage(sessionKey(initialChar, initialScene)) : null)
  )
  const [provider, setProvider] = useState("")
  const [model, setModel] = useState("")
  const [targetNpc, setTargetNpc] = useState("")
  const [input, setInput] = useState("")
  const [editingFailed, setEditingFailed] = useState<DisplayMessage>()
  const [following, setFollowing] = useState(true)
  const [messages, setMessages] = useState<DisplayMessage[]>([])
  const [hydratedFor, setHydratedFor] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [sttWarning, setSttWarning] = useState("")
  const [paletteIndex, setPaletteIndex] = useState(0)
  const [memoriesCollapsed, setMemoriesCollapsed] = useState(false)
  const [memoriesSheet, setMemoriesSheet] = useState(false)
  const recorder = useRecorder()
  const abortRef = useRef<AbortController | null>(null)
  const transcriptRef = useRef<HTMLDivElement>(null)
  const transcriptContentRef = useRef<HTMLDivElement>(null)
  const followRef = useRef(true)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const byId = useMemo(() => new Map((chars ?? []).map((c) => [c.id, c])), [chars])
  const selectedChar = byId.get(charId)
  const { data: scenes } = useScenes(charId || undefined)
  const { data: sceneChars } = useSceneCharacters(sceneId || undefined)
  const { data: memories } = useMemories(charId || undefined, { limit: 12 })
  const history = useMessages(sessionId ?? undefined)
  const scene = scenes?.find((s) => s.id === sceneId)
  const endedScene = scene?.status === "ended"
  const startScene = useStartScene()
  const palette = matchCommands(input)

  // Forget a remembered character that no longer exists.
  useEffect(() => {
    if (chars && charId && !byId.has(charId)) {
      setCharId("")
      setSessionId(null)
      writeStorage(LAST_CHARACTER_KEY, null)
    }
  }, [chars, charId, byId])

  // Restore a persisted conversation once its messages have loaded.
  useEffect(() => {
    if (!sessionId || hydratedFor === sessionId || !history.data) return
    setMessages(history.data.map((m) => fromHistory(m, byId)))
    setHydratedFor(sessionId)
  }, [sessionId, hydratedFor, history.data, byId])

  useEffect(() => {
    const transcript = transcriptRef.current
    const content = transcriptContentRef.current
    if (!transcript || !content) return
    const observer = new ResizeObserver(() => {
      if (followRef.current) transcript.scrollTop = transcript.scrollHeight
    })
    observer.observe(transcript)
    observer.observe(content)
    return () => observer.disconnect()
  }, [])

  const jumpToLatest = () => {
    followRef.current = true
    setFollowing(true)
    if (transcriptRef.current) transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
  }

  const stopCurrentRequest = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setBusy(false)
  }

  // Grow the composer with its content (up to a limit).
  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`
  }, [input])

  useEffect(() => setPaletteIndex(0), [input])

  // Abort any in-flight request and audio when leaving the page.
  useEffect(() => () => {
    abortRef.current?.abort()
    abortRef.current = null
    stopAudio()
  }, [])

  const switchConversation = (nextChar: string, nextScene: string) => {
    stopCurrentRequest()
    stopAudio()
    setSessionId(nextChar ? readStorage(sessionKey(nextChar, nextScene)) : null)
    setHydratedFor(null)
    setMessages([])
    setEditingFailed(undefined)
    setInput("")
    jumpToLatest()
    setTargetNpc("")
    setSttWarning("")
    writeStorage(LAST_CHARACTER_KEY, nextChar || null)
    void navigate({ search: { character: nextChar || undefined, scene: nextScene || undefined }, replace: true })
  }

  const handleCharChange = (id: string) => {
    setCharId(id)
    setSceneId("")
    switchConversation(id, "")
  }

  const handleSceneChange = (id: string) => {
    setSceneId(id)
    switchConversation(charId, id)
  }

  const handleNewConversation = () => {
    stopCurrentRequest()
    writeStorage(sessionKey(charId, sceneId), null)
    setSessionId(null)
    setHydratedFor(null)
    setMessages([])
    setEditingFailed(undefined)
    setInput("")
    jumpToLatest()
    void navigate({ search: { character: charId || undefined, scene: sceneId || undefined }, replace: true })
  }

  const send = async (raw: string, retryTurnId?: string) => {
    const text = raw.trim()
    if (!text || !charId || abortRef.current || endedScene) return
    // Sending a turn is an interruption: stop any NPC speech still playing.
    stopAudio()
    const isCommand = text.startsWith("/")
    const isRetry = /^\/retry\b/i.test(text)
    const turnId = isCommand ? undefined : retryTurnId ?? crypto.randomUUID()
    const requestSession = sessionId ?? (turnId ? crypto.randomUUID() : undefined)

    const controller = new AbortController()
    abortRef.current = controller
    setBusy(true)
    if (turnId) {
      jumpToLatest()
      setSessionId(requestSession ?? null)
      setHydratedFor(requestSession ?? null)
      setMessages((prev) => retryTurnId
        ? prev.map((m) => (m.id === turnId ? { ...m, failedReply: undefined } : m))
        : [...prev, { id: turnId, role: "user", content: text, at: now() }])
    }
    const streamId = nextId()
    let started = false
    let receivedDone = false

    const updateStream = (patch: Partial<DisplayMessage> | ((m: DisplayMessage) => Partial<DisplayMessage>)) =>
      setMessages((prev) => prev.map((m) => (m.id === streamId ? { ...m, ...(typeof patch === "function" ? patch(m) : patch) } : m)))

    try {
      for await (const event of api.chatStream(
        {
          character_id: charId,
          message: text,
          session_id: requestSession,
          client_turn_id: turnId,
          scene_id: sceneId || undefined,
          provider: provider || undefined,
          model: model.trim() || undefined,
          target_npc: groupScene ? addressee?.id : undefined,
        },
        controller.signal
      )) {
        if (abortRef.current !== controller) return
        if (event.type === "session") {
          setSessionId(event.session_id)
          setHydratedFor(event.session_id)
        } else if (event.type === "meta") {
          started = true
          setMessages((prev) => [
            ...prev,
            {
              id: streamId, role: "assistant", content: "", streaming: true, at: now(),
              name: event.character_name, characterId: event.character_id,
              speakerReason:
                event.speaker_reason && event.speaker_reason !== "single candidate"
                  ? event.speaker_reason
                  : undefined,
            },
          ])
        } else if (event.type === "token") {
          updateStream((m) => ({ content: m.content + event.text }))
        } else if (event.type === "replace") {
          updateStream({ content: event.text })
        } else if (event.type === "done") {
          receivedDone = true
          const res = event.response
          if (turnId && res.command_type === "error") throw new Error(res.message)
          const final = fromResponse(res)
          setMessages((prev) => {
            if (isRetry) {
              const saved = prev.filter((m) => m.id !== streamId)
              const last = saved.findLastIndex((m) => m.role === "assistant")
              if (res.command_type === "retry" && last >= 0) {
                return saved.map((m, index) => (index === last ? { ...final, id: m.id } : m))
              }
              return [...saved, final]
            }
            return started ? prev.map((m) => (m.id === streamId ? { ...final, id: streamId } : m)) : [...prev, final]
          })
          let activeScene = sceneId
          if (res.command_type === "scene" && res.scene_id && res.scene_id !== sceneId) {
            // `/scene set` created a new scene: follow it and keep the conversation.
            activeScene = res.scene_id
            setSceneId(res.scene_id)
            void navigate({ search: { character: charId, scene: res.scene_id }, replace: true })
          }
          writeStorage(sessionKey(charId, activeScene), res.session_id)
          afterChat(res)
        } else if (event.type === "error") {
          throw new Error(event.detail)
        }
      }
      if (!receivedDone) throw new Error("The reply stream ended before the reply was complete.")
    } catch (err) {
      if (abortRef.current !== controller) return
      const aborted = controller.signal.aborted
      setMessages((prev) => {
        if (turnId) {
          return prev.filter((m) => m.id !== streamId).map((m) => m.id === turnId
            ? { ...m, failedReply: aborted ? "Reply stopped." : errorText(err) }
            : m)
        }
        const next = isRetry
          ? prev.filter((m) => m.id !== streamId)
          : prev.map((m) =>
            m.id === streamId ? { ...m, streaming: false, content: m.content + (aborted ? " …(stopped)" : "") } : m
          )
        return aborted ? next : [...next, { id: nextId(), role: "system", content: errorText(err), error: true, at: now() }]
      })
    } finally {
      if (abortRef.current === controller) {
        updateStream({ streaming: false })
        abortRef.current = null
        setBusy(false)
      }
    }
  }

  const handleSend = () => {
    if (endedScene || abortRef.current || !input.trim()) return
    const text = input
    const retryTurnId = text.trim() === editingFailed?.content ? editingFailed.id : undefined
    setInput("")
    setEditingFailed(undefined)
    void send(text, retryTurnId)
  }

  const handleStop = () => {
    abortRef.current?.abort()
  }

  const completeCommand = (command: string) => {
    setInput(`${command} `)
    inputRef.current?.focus()
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (palette.length) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault()
        const step = e.key === "ArrowDown" ? 1 : -1
        setPaletteIndex((i) => (i + step + palette.length) % palette.length)
        return
      }
      if (e.key === "Tab" || (e.key === "Enter" && !e.shiftKey)) {
        e.preventDefault()
        completeCommand(palette[paletteIndex]?.command ?? palette[0].command)
        return
      }
      if (e.key === "Escape") {
        e.preventDefault()
        setInput("")
        return
      }
    }
    if (e.key === "Escape" && busy) {
      e.preventDefault()
      handleStop()
    } else if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleMic = async () => {
    if (recorder.recording) {
      recorder.stop()
      return
    }
    // Barge-in: starting to speak cuts off the current reply.
    stopAudio()
    setSttWarning("")
    try {
      await recorder.start(async (audio) => {
        setTranscribing(true)
        try {
          const result = await api.stt(audio, {
            characterId: charId || undefined,
            sceneId: sceneId || undefined,
            sessionId: sessionId ?? undefined,
          })
          if (result.text) {
            setInput((prev) => (prev ? `${prev} ${result.text}` : result.text))
            setSttWarning(result.low_confidence
              ? "Low-confidence transcription — check the text before sending."
              : "")
          } else if (!result.vad_passed) {
            setSttWarning("No speech detected — the recording was silent or too quiet.")
          } else {
            setSttWarning("No speech detected — try again, closer to the microphone.")
          }
        } catch (err) {
          setSttWarning("Transcription failed — type your message or try again.")
          notify.error("Transcription failed", err)
        } finally {
          setTranscribing(false)
        }
      })
    } catch (err) {
      notify.error("Microphone unavailable", err)
    }
  }

  const toggleMemories = () => {
    if (isDesktop()) setMemoriesCollapsed((c) => !c)
    else setMemoriesSheet(true)
  }

  const sceneItems = [
    { value: null, label: "No scene" },
    ...(scenes ?? []).map((s) => ({ value: s.id, label: `${s.name || "Untitled"}${s.status === "ended" ? " (ended)" : ""}` })),
  ]
  const defaultProvider = providers?.find((p) => p.default)?.name
  const providerItems = [
    { value: null, label: `Default${defaultProvider ? ` (${defaultProvider})` : ""}` },
    ...(providers ?? []).map((p) => ({ value: p.name, label: p.name })),
  ]
  const npcItems = [
    { value: null, label: "Auto" },
    ...(sceneChars ?? []).map((c) => ({ value: c.id, label: c.name })),
  ]
  const groupScene = (sceneChars?.length ?? 0) > 1
  const addressee = groupScene ? sceneChars?.find((character) => character.id === targetNpc) : selectedChar
  const lastAssistantId = [...messages].reverse().find((m) => m.role === "assistant")?.id
  const waitingForFirstToken = busy && !messages.some((m) => m.streaming)

  return (
    <div className="flex h-full gap-6">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="mb-2 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-2 gap-y-1 border-b border-border pb-2 sm:mb-3 xl:flex" role="group" aria-label="Chat controls">
          <div className="flex min-w-0 items-center gap-2 xl:max-w-56">
            {selectedChar && <CharacterAvatar name={selectedChar.name} className="hidden size-8 shrink-0 sm:flex" />}
            <CharacterSelect value={charId} onChange={handleCharChange} className="w-full min-w-0 font-serif font-semibold" />
          </div>
          {charId && (
            <div className="col-span-2 row-start-2 flex min-w-0 items-center gap-1 xl:flex-1">
              <Select value={sceneId || null} onValueChange={(v) => handleSceneChange((v as string | null) ?? "")} items={sceneItems}>
                <SelectTrigger className="min-w-0 flex-1 border-transparent bg-transparent text-muted-foreground xl:max-w-64" aria-label="Scene" title={scene?.description || undefined}>
                  <MapIcon className="size-4 text-gold" /> <SelectValue placeholder="No scene" />
                </SelectTrigger>
                <SelectContent>
                  {sceneItems.map((s) => <SelectItem key={s.value ?? "none"} value={s.value}>{s.label}</SelectItem>)}
                </SelectContent>
              </Select>
              {groupScene && (
                <Popover>
                  <PopoverTrigger render={<Button variant="ghost" className="min-h-10 shrink-0" aria-label="View cast" />}>
                    <Users className="size-4" /> {sceneChars?.length} NPCs
                  </PopoverTrigger>
                  <PopoverContent className="space-y-2">
                    <p className="font-medium">In this scene</p>
                    <ul className="space-y-2">
                      {sceneChars?.map((character) => <li key={character.id} className="text-sm">{character.name}</li>)}
                    </ul>
                  </PopoverContent>
                </Popover>
              )}
            </div>
          )}
          <div className="col-start-2 row-start-1 ml-auto flex items-center gap-1">
            <Popover>
              <PopoverTrigger render={<Button variant="outline" size="sm" className="min-h-10" disabled={!charId} />}>
                <SlidersHorizontal className="size-3.5" /> Session
              </PopoverTrigger>
              <PopoverContent className="space-y-3">
                <SettingRow label="Language model">
                  <Select
                    value={provider || null}
                    onValueChange={(v) => {
                      setProvider((v as string | null) ?? "")
                      setModel("")
                    }}
                    items={providerItems}
                  >
                    <SelectTrigger className="w-full" aria-label="LLM provider">
                      <SelectValue placeholder="Default provider" />
                    </SelectTrigger>
                    <SelectContent>
                      {providerItems.map((p) => (
                        <SelectItem key={p.value ?? "default"} value={p.value}>{p.label}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </SettingRow>
                <SettingRow label="Model">
                  <Input
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder="Provider default"
                    aria-label="Model"
                  />
                </SettingRow>
                <Button
                  variant="ghost"
                  size="sm"
                  className="w-full justify-start"
                  onClick={handleNewConversation}
                  disabled={!sessionId && messages.length === 0}
                >
                  <RotateCcw className="size-3.5" /> Start a new conversation
                </Button>
              </PopoverContent>
            </Popover>
            <Button variant="ghost" size="icon" className="size-11" onClick={toggleMemories} aria-label="Toggle memories" title="Memories">
              <Brain className="size-4" />
            </Button>
          </div>
        </header>

        <div ref={transcriptRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain pr-1" role="region" aria-label="Conversation transcript" aria-live="polite" tabIndex={0} onScroll={(event) => {
          const transcript = event.currentTarget
          const nearBottom = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight <= 48
          followRef.current = nearBottom
          setFollowing(nearBottom)
        }}>
          <div ref={transcriptContentRef} className="space-y-4">
            {!charId ? (
              <EmptyState
                icon={MessageSquare}
                title="Select a character and start chatting"
                description="Pick who you want to talk to. Conversations are saved per character and scene."
                action={
                  chars && chars.length === 0 ? (
                    <Button render={<Link to="/characters" search={{ action: "create" }} />} nativeButton={false} variant="outline">Create a character</Button>
                  ) : undefined
                }
              />
            ) : messages.length === 0 && history.isFetching ? (
              <div className="space-y-3">
                <Skeleton className="h-16 w-3/4" />
                <Skeleton className="ml-auto h-10 w-1/2" />
              </div>
            ) : messages.length === 0 ? (
              <EmptyState
                icon={MessageSquare}
                title={addressee ? `Say something to ${addressee.name}` : "Say something to the cast"}
                description={<>Type <kbd className="rounded border px-1 font-mono text-xs">/</kbd> for DM commands like narration or forcing an NPC line.</>}
              />
            ) : (
              messages.map((msg) => (
                <ChatMessage
                  key={msg.id}
                  message={msg}
                  speaker={byId.get(msg.characterId ?? "")}
                  isLastReply={msg.id === lastAssistantId}
                  busy={busy}
                  onRegenerate={() => void send("/retry")}
                  onRetry={msg.failedReply && !endedScene ? () => {
                    if (editingFailed?.id === msg.id && input.trim() === msg.content) {
                      setInput("")
                      setEditingFailed(undefined)
                    }
                    void send(msg.content, msg.id)
                  } : undefined}
                  onEdit={msg.failedReply ? () => {
                    setEditingFailed(msg)
                    setInput(msg.content)
                    inputRef.current?.focus({ preventScroll: true })
                  } : undefined}
                />
              ))
            )}
            {waitingForFirstToken && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" /> {addressee ? `${addressee.name} is thinking…` : "Waiting for a reply…"}
              </div>
            )}
          </div>
        </div>

        {!following && <Button variant="outline" className="mt-1 min-h-10 self-center" onClick={jumpToLatest}><ArrowDown className="size-4" /> Jump to latest</Button>}

        {charId && !endedScene && messages.length === 0 && !history.isFetching && <ModelStatus provider={provider || undefined} />}

        {sttWarning && (
          <div
            role="status"
            className="mt-2 flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300"
          >
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
            <span className="flex-1">{sttWarning}</span>
            <button
              type="button"
              onClick={() => setSttWarning("")}
              aria-label="Dismiss transcription warning"
              className="rounded p-0.5 hover:bg-amber-500/20"
            >
              <X className="size-3.5" />
            </button>
          </div>
        )}

        {endedScene && (
          <div
            role="status"
            className="mt-3 flex items-center gap-2 rounded-lg border border-border bg-muted/50 px-3 py-2 text-xs text-muted-foreground"
          >
            <AlertTriangle className="size-3.5 shrink-0" aria-hidden="true" />
            <span className="flex-1">This scene has ended. Reopen it to keep talking, or start a new conversation.</span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => sceneId && void startScene.mutateAsync(sceneId)}
              disabled={startScene.isPending}
            >
              {startScene.isPending ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <RotateCcw className="size-3.5" />
              )}
              Reopen
            </Button>
          </div>
        )}

        {groupScene && (
          <div className="mt-2 flex items-center gap-1">
            <label htmlFor="chat-addressee" className="text-sm text-muted-foreground">To:</label>
            <Select value={addressee?.id ?? null} onValueChange={(v) => setTargetNpc((v as string | null) ?? "")} items={npcItems}>
              <SelectTrigger id="chat-addressee" aria-label="Address" className="min-h-10 max-w-60 border-transparent bg-transparent" disabled={endedScene || busy}>
                <SelectValue placeholder="Auto" />
              </SelectTrigger>
              <SelectContent>
                {npcItems.map((n) => <SelectItem key={n.value ?? "auto"} value={n.value}>{n.label}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        )}

        <div className={cn("relative flex gap-2", groupScene ? "mt-1" : "mt-3")}>
          {palette.length > 0 && (
            <div
              role="listbox"
              aria-label="DM commands"
              className="absolute bottom-full left-0 z-20 mb-2 w-full max-w-md overflow-hidden rounded-xl bg-popover p-1 text-sm shadow-lg ring-1 ring-foreground/10"
            >
              {palette.map((c, i) => (
                <button
                  key={c.command}
                  type="button"
                  role="option"
                  aria-selected={i === paletteIndex}
                  onMouseDown={(e) => {
                    e.preventDefault()
                    completeCommand(c.command)
                  }}
                  className={cn(
                    "flex w-full items-baseline gap-2 rounded-md px-2 py-1.5 text-left",
                    i === paletteIndex ? "bg-accent text-accent-foreground" : "hover:bg-muted"
                  )}
                >
                  <span className="font-mono text-primary">{c.command}</span>
                  <span className="font-mono text-xs text-muted-foreground">{c.args}</span>
                  <span className="ml-auto text-xs text-muted-foreground">{c.description}</span>
                </button>
              ))}
            </div>
          )}
          <div className="relative flex-1">
            <Textarea
              ref={inputRef}
              placeholder={
                endedScene
                  ? "This scene has ended"
                  : charId
                    ? addressee ? `Speak to ${addressee.name}... (/ for commands)` : "Say something… (/ for commands)"
                    : "Select a character first..."
              }
              aria-label="Message"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              rows={1}
              className="min-h-[48px] resize-none pr-14 text-base sm:text-sm"
              disabled={!charId || endedScene}
            />
            {charId && recorder.supported && (
              <Button
                size="icon"
                variant="ghost"
                className="absolute right-0.5 bottom-0.5 size-11"
                onClick={handleMic}
                disabled={transcribing || endedScene}
                aria-label={recorder.recording ? "Stop recording" : "Record voice"}
              >
                {transcribing ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : recorder.recording ? (
                  <MicOff className="size-4 text-red-500" />
                ) : (
                  <Mic className="size-4" />
                )}
              </Button>
            )}
          </div>
          {busy ? (
            <Button size="icon-lg" variant="outline" onClick={handleStop} aria-label="Stop" title="Stop (Esc)" className="size-11 self-end">
              <Square className="size-4" />
            </Button>
          ) : (
            <Button
              size="icon-lg"
              onClick={handleSend}
              disabled={!charId || !input.trim() || endedScene}
              aria-label="Send"
              className="size-11 self-end"
            >
              <Send className="size-4" />
            </Button>
          )}
        </div>
      </div>

      {!memoriesCollapsed && (
        <aside className="hidden w-64 shrink-0 lg:block">
          <MemoryPanel memories={memories} sessionId={sessionId} />
        </aside>
      )}
      <Sheet open={memoriesSheet} onOpenChange={setMemoriesSheet}>
        <SheetContent side="right" className="w-72 p-4">
          <SheetTitle className="sr-only">Memories</SheetTitle>
          <MemoryPanel memories={memories} sessionId={sessionId} />
        </SheetContent>
      </Sheet>
    </div>
  )
}

function SettingRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      {children}
    </div>
  )
}

function MemoryPanel({ memories, sessionId }: { memories: MemoryEntry[] | undefined; sessionId: string | null }) {
  return (
    <div className="space-y-3 rounded-xl bg-card/60 p-4 ring-1 ring-foreground/10">
      <div className="flex items-center gap-2">
        <Brain className="size-4 text-gold" />
        <span className="font-serif font-semibold">Memories</span>
      </div>
      {memories && memories.length > 0 ? (
        <ul className="space-y-2">
          {memories.map((m) => (
            <li key={m.id} className="border-l-2 border-primary/40 pl-2 text-xs">
              <p className="font-medium">{m.summary}</p>
              <p className="text-muted-foreground capitalize">{m.memory_type}</p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-muted-foreground">No memories extracted yet</p>
      )}
      {sessionId && <p className="truncate text-[10px] text-muted-foreground/70" title={sessionId}>Session {sessionId.slice(0, 8)}</p>}
    </div>
  )
}

function formatTime(iso?: string) {
  if (!iso) return undefined
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? undefined : date.toLocaleString()
}

function ChatMessage({
  message,
  speaker,
  isLastReply,
  busy,
  onRegenerate,
  onRetry,
  onEdit,
}: {
  message: DisplayMessage
  speaker?: Character
  isLastReply: boolean
  busy: boolean
  onRegenerate: () => void
  onRetry?: () => void
  onEdit?: () => void
}) {
  const time = formatTime(message.at)

  if (message.role === "narrator") {
    return (
      <div className="mx-auto max-w-2xl border-y border-narration/30 px-4 py-2 text-center font-serif text-[15px] text-narration italic" title={time} data-role="narrator">
        <RichText text={message.content} />
      </div>
    )
  }
  if (message.role === "dm" || message.role === "system") {
    return (
      <div className="flex justify-center" data-role={message.role}>
        <p
          title={time}
          className={cn(
            "max-w-xl rounded-full px-3 py-1 text-xs whitespace-pre-wrap",
            message.error ? "bg-destructive/10 text-destructive" : message.role === "dm" ? "bg-dm/10 text-dm" : "bg-muted text-muted-foreground"
          )}
        >
          {message.role === "dm" && <span className="font-semibold">DM · OOC: </span>}
          {message.content}
        </p>
      </div>
    )
  }
  if (message.role === "user") {
    return (
      <div className="flex flex-col items-end gap-1" data-role="user">
        <div title={time} className="max-w-[85%] rounded-2xl rounded-br-sm bg-bubble-user px-4 py-2.5 text-sm whitespace-pre-wrap break-words sm:max-w-[75%]">
          {message.content}
        </div>
        {message.failedReply && (
          <div className="max-w-[85%] text-right">
            <p role="status" className="text-sm text-destructive">{message.failedReply}</p>
            <div className="flex flex-wrap justify-end gap-1">
              {onRetry && <Button variant="ghost" className="min-h-11" onClick={onRetry} disabled={busy}>Retry</Button>}
              <Button variant="ghost" className="min-h-11" onClick={onEdit} disabled={busy}>Edit message</Button>
            </div>
          </div>
        )}
      </div>
    )
  }

  const name = message.name ?? speaker?.name ?? "?"
  const intentLabel = message.intent?.replace(/_/g, " ")
  return (
    <div className="group flex gap-3" data-role="assistant">
      <CharacterAvatar name={name} className="mt-1 size-8 text-xs" />
      <div className="max-w-[80%] min-w-0">
        <div className="mb-1 flex items-center gap-2">
          <p className="font-serif text-sm font-semibold">{name}</p>
          {intentLabel && message.intent !== "in_character" && (
            <Badge
              variant={message.guardrailBlocked ? "destructive" : "outline"}
              className="text-[10px]"
              title={
                message.guardrailBlocked
                  ? "A guardrail answered instead of the character"
                  : "How the classifier read your message"
              }
            >
              {message.guardrailBlocked ? `blocked · ${intentLabel}` : intentLabel}
            </Badge>
          )}
          {message.emotion && message.emotion !== "neutral" && (
            <Badge variant="secondary" className="text-[10px]">{message.emotion}</Badge>
          )}
          {message.speakerReason && (
            <span
              className="text-[10px] text-muted-foreground"
              title="Why this character answered in the scene"
            >
              {message.speakerReason}
            </span>
          )}
        </div>
        <div
          title={time}
          className={cn(
            "rounded-2xl rounded-tl-sm bg-bubble-npc px-4 py-2.5 font-serif text-[15px] leading-relaxed whitespace-pre-wrap ring-1 ring-foreground/10",
            message.streaming && "streaming-caret"
          )}
        >
          <RichText text={message.content} />
        </div>
        {!message.streaming && (
          <MessageActions
            text={message.content}
            speaker={speaker}
            visible={isLastReply}
            onRegenerate={isLastReply && !busy ? onRegenerate : undefined}
          />
        )}
      </div>
    </div>
  )
}

function MessageActions({
  text,
  speaker,
  visible,
  onRegenerate,
}: {
  text: string
  speaker?: Character
  visible: boolean
  onRegenerate?: () => void
}) {
  const [speaking, setSpeaking] = useState(false)
  const [loadingAudio, setLoadingAudio] = useState(false)
  const playerRef = useRef<ReturnType<typeof playPcmStream> | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => () => {
    abortRef.current?.abort()
    playerRef.current?.stop()
  }, [])

  const speak = async () => {
    if (speaking || loadingAudio) {
      abortRef.current?.abort()
      playerRef.current?.stop()
      return
    }
    const controller = new AbortController()
    abortRef.current = controller
    setLoadingAudio(true)
    const player = playPcmStream({
      onFirstAudio: () => {
        setLoadingAudio(false)
        setSpeaking(true)
      },
      onEnd: () => {
        setLoadingAudio(false)
        setSpeaking(false)
        playerRef.current = null
        abortRef.current = null
      },
    })
    playerRef.current = player
    try {
      for await (const event of api.ttsStream(
        text,
        speaker?.voice_preset,
        speaker?.voice_speed,
        speaker?.voice_style,
        controller.signal
      )) {
        if (event.type === "audio") player.push(event.pcm, event.sample_rate)
        else if (event.type === "done") player.finish()
        else if (event.type === "error") throw new Error(event.detail)
      }
      // The backend always sends `done`; finish defensively for truncated streams.
      player.finish()
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        notify.error("Text-to-speech failed", err)
      }
      player.stop()
    } finally {
      setLoadingAudio(false)
    }
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      notify.success("Copied to clipboard")
    } catch (err) {
      notify.error("Copy failed", err)
    }
  }

  return (
    <div
      className={cn(
        "mt-1 flex gap-0.5 transition-opacity",
        visible ? "opacity-100" : "pointer-fine:opacity-0 pointer-fine:group-hover:opacity-100 focus-within:opacity-100"
      )}
    >
      {onRegenerate && (
        <Button variant="ghost" size="xs" className="min-h-11 sm:min-h-8" onClick={onRegenerate} aria-label="Regenerate">
          <RefreshCw /> Regenerate
        </Button>
      )}
      <Button variant="ghost" size="icon-xs" className="size-11 sm:size-8" onClick={copy} aria-label="Copy" title="Copy">
        <Copy />
      </Button>
      <Button
        variant="ghost"
        size="icon-xs"
        className="size-11 sm:size-8"
        onClick={speak}
        aria-label={speaking || loadingAudio ? "Stop reading" : "Read aloud"}
        title={speaking || loadingAudio ? "Stop reading" : "Read aloud"}
      >
        {loadingAudio ? <Loader2 className="animate-spin" /> : <Volume2 className={cn(speaking && "text-primary")} />}
      </Button>
    </div>
  )
}
