import { useState, useRef, useEffect, useCallback } from "react"
import { useCharacters } from "@/lib/api/characters"
import { useScenes, useSceneCharacters } from "@/lib/api/scenes"
import { useChat } from "@/lib/api/chat"
import { useMemories } from "@/lib/api/memories"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { Card, CardContent } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Send, Square, Brain, Volume2, Mic, MicOff } from "lucide-react"

interface DisplayMessage {
  role: "user" | "assistant" | "dm" | "narrate"
  content: string
  name?: string
}

export default function Chat() {
  const { data: chars } = useCharacters()
  const [charId, setCharId] = useState("")
  const [sceneId, setSceneId] = useState("")
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [input, setInput] = useState("")
  const [messages, setMessages] = useState<DisplayMessage[]>([])
  const [isPending, setIsPending] = useState(false)
  const [isListening, setIsListening] = useState(false)
  const chatMut = useChat()
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const recognitionRef = useRef<SpeechRecognition | null>(null)

  const { data: scenes } = useScenes(charId || undefined)
  const { data: sceneChars } = useSceneCharacters(sceneId || undefined)
  const { data: memories } = useMemories(charId || undefined)

  const selectedChar = chars?.find((c) => c.id === charId)

  const handleSend = useCallback(async () => {
    if (!input.trim() || !charId || isPending) return

    const userMsg: DisplayMessage = { role: "user", content: input }
    setMessages((prev) => [...prev, userMsg])
    setInput("")
    setIsPending(true)

    try {
      const res = await chatMut.mutateAsync({
        character_id: charId,
        message: input,
        session_id: sessionId ?? undefined,
        scene_id: sceneId || undefined,
      })

      setSessionId(res.session_id)

      let role: DisplayMessage["role"] = "assistant"
      let name = selectedChar?.name
      if (res.command_type === "narrate") {
        role = "narrate"
        name = "Narration"
      } else if (res.command_type) {
        role = "dm"
        name = "DM"
      }

      const assistantMsg: DisplayMessage = { role, content: res.message, name }
      setMessages((prev) => [...prev, assistantMsg])
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Chat failed. Is the backend running?", name: "System" },
      ])
    } finally {
      setIsPending(false)
    }
  }, [input, charId, sessionId, sceneId, isPending, chatMut, selectedChar])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

  const handleClear = () => {
    setMessages([])
    setSessionId(null)
  }

  const startListening = useCallback(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SpeechRecognition) return

    const recognition = new SpeechRecognition()
    recognition.continuous = false
    recognition.interimResults = false
    recognition.lang = "en-US"

    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript
      setInput((prev) => (prev ? prev + " " + transcript : transcript))
      setIsListening(false)
    }

    recognition.onerror = () => setIsListening(false)
    recognition.onend = () => setIsListening(false)

    recognitionRef.current = recognition
    recognition.start()
    setIsListening(true)
  }, [])

  const stopListening = useCallback(() => {
    recognitionRef.current?.stop()
    setIsListening(false)
  }, [])

  return (
    <div className="h-full flex gap-6">
      <div className="flex-1 flex flex-col">
        <div className="flex items-center gap-3 mb-4 flex-wrap">
          <Select value={charId} onValueChange={(v) => { setCharId(v || ""); setSceneId(""); setMessages([]); setSessionId(null) }}>
            <SelectTrigger className="w-48">
              <SelectValue placeholder="Select character" />
            </SelectTrigger>
            <SelectContent>
              {chars?.map((c) => (
                <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={sceneId} onValueChange={(v) => setSceneId(v || "")}>
            <SelectTrigger className="w-48">
              <SelectValue placeholder="No scene" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="">No scene</SelectItem>
              {scenes?.map((s) => (
                <SelectItem key={s.id} value={s.id}>
                  {s.name} ({s.status})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          {sceneChars && sceneChars.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Participants: {sceneChars.map((c) => c.name).join(", ")}
            </p>
          )}
        </div>

        <div className="flex-1 overflow-y-auto space-y-3 mb-4 pr-2">
          {messages.length === 0 && (
            <div className="text-center text-muted-foreground py-12">
              <p>Select a character and start chatting</p>
              <p className="text-xs mt-1">Messages persist across sessions</p>
            </div>
          )}
          {messages.map((msg, i) => (
            <ChatBubble key={i} message={msg} />
          ))}
          {isPending && (
            <div className="flex items-center gap-2 text-muted-foreground">
              <Skeleton className="size-8 rounded-full" />
              <Skeleton className="h-4 w-48" />
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        <div className="flex gap-2">
          <div className="relative flex-1">
            <Textarea
              placeholder={charId ? `Speak to ${selectedChar?.name}...` : "Select a character first..."}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend() } }}
              className="min-h-[60px] pr-10"
              disabled={!charId || isPending}
            />
            {charId && window.SpeechRecognition !== undefined && (
              <Button
                size="icon"
                variant="ghost"
                className="absolute bottom-2 right-2 size-7"
                onClick={isListening ? stopListening : startListening}
              >
                {isListening ? <MicOff className="size-4 text-red-500" /> : <Mic className="size-4" />}
              </Button>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <Button size="icon" onClick={handleSend} disabled={!charId || !input.trim() || isPending}>
              <Send className="size-4" />
            </Button>
            <Button size="icon" variant="outline" onClick={handleClear}>
              <Square className="size-4" />
            </Button>
          </div>
        </div>
      </div>

      <div className="w-64 shrink-0 hidden lg:block">
        <Card>
          <CardContent className="p-4 space-y-3">
            <div className="flex items-center gap-2">
              <Brain className="size-4" />
              <span className="text-sm font-medium">Memories</span>
            </div>
            {sessionId && <p className="text-xs text-muted-foreground break-all">Session: {sessionId.slice(0, 16)}...</p>}
            {memories && memories.length > 0 ? (
              memories.slice(0, 10).map((m) => (
                <div key={m.id} className="text-xs border-l-2 border-muted pl-2">
                  <p className="font-medium">{m.summary}</p>
                  <p className="text-muted-foreground">({m.memory_type})</p>
                </div>
              ))
            ) : (
              <p className="text-xs text-muted-foreground">No memories extracted yet</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function ChatBubble({ message }: { message: DisplayMessage }) {
  const [speaking, setSpeaking] = useState(false)
  const hash = (message.name ?? message.role).split("").reduce((a, c) => a + c.charCodeAt(0), 0)
  const hue = hash % 360
  const isUser = message.role === "user"

  const bubbleClass =
    message.role === "dm" ? "bg-yellow-100 dark:bg-yellow-900/20 border-yellow-300" :
    message.role === "narrate" ? "bg-purple-100 dark:bg-purple-900/20 border-purple-300 italic" :
    isUser ? "bg-primary/10 border-primary/20" :
    "bg-muted border-border"

  const handleSpeak = () => {
    if ("speechSynthesis" in window) {
      if (speaking) {
        window.speechSynthesis.cancel()
        setSpeaking(false)
        return
      }
      const utterance = new SpeechSynthesisUtterance(message.content)
      utterance.onend = () => setSpeaking(false)
      utterance.onerror = () => setSpeaking(false)
      window.speechSynthesis.speak(utterance)
      setSpeaking(true)
    }
  }

  return (
    <div className={`flex gap-3 ${isUser ? "flex-row-reverse" : ""}`}>
      <div
        className="size-8 rounded-full flex items-center justify-center text-white text-xs font-bold shrink-0"
        style={{ backgroundColor: `hsl(${hue}, 60%, 50%)` }}
      >
        {(message.name ?? "?")[0]?.toUpperCase() ?? "?"}
      </div>
      <div className={`max-w-[70%] rounded-lg p-3 border ${bubbleClass}`}>
        {message.name && !isUser && (
          <div className="flex items-center justify-between mb-1">
            <p className="text-xs font-medium opacity-70">{message.name}</p>
            {!isUser && "speechSynthesis" in window && (
              <Button
                size="icon"
                variant="ghost"
                className="size-5"
                onClick={handleSpeak}
                title={speaking ? "Stop" : "Read aloud"}
              >
                <Volume2 className={`size-3 ${speaking ? "text-primary" : ""}`} />
              </Button>
            )}
          </div>
        )}
        <p className="text-sm whitespace-pre-wrap">{message.content}</p>
      </div>
    </div>
  )
}
