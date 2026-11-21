import { useCallback, useEffect, useRef, useState } from "react"

/** One app-wide playback at a time; starting a new clip stops the previous one. */
interface ActivePlayback {
  stop: () => void
}

let current: ActivePlayback | null = null

export function stopAudio() {
  current?.stop()
}

export function playBlob(blob: Blob, onEnd?: () => void): () => void {
  stopAudio()
  const url = URL.createObjectURL(blob)
  const audio = new Audio(url)
  const entry = {
    audio,
    url,
    stop: () => {
      audio.pause()
      URL.revokeObjectURL(url)
      if (current === entry) current = null
      onEnd?.()
    },
  }
  audio.onended = entry.stop
  audio.onerror = entry.stop
  current = entry
  audio.play().catch(entry.stop)
  return entry.stop
}

export interface PcmStreamPlayer {
  /** Queue one base64 little-endian PCM16 chunk at the given sample rate. */
  push: (pcmBase64: string, sampleRate: number) => void
  /** Mark the stream complete; playback ends after queued chunks finish. */
  finish: () => void
  /** Stop immediately, discard the queue and release the AudioContext. */
  stop: () => void
}

function audioContextCtor(): typeof AudioContext {
  const legacy = window as Window & { webkitAudioContext?: typeof AudioContext }
  const Ctor = window.AudioContext ?? legacy.webkitAudioContext
  if (!Ctor) throw new Error("This browser does not support Web Audio playback")
  return Ctor
}

/**
 * Schedule streaming PCM chunks with the Web Audio API.
 *
 * Chunks are scheduled back-to-back with a small lead so the first sentence can
 * start while the rest of the reply is still being synthesized. Creating the
 * player must happen inside the click that starts playback: browsers require a
 * user gesture to start an AudioContext.
 */
export function playPcmStream(options: {
  onFirstAudio?: () => void
  onEnd?: () => void
} = {}): PcmStreamPlayer {
  stopAudio()
  const context = new (audioContextCtor())()

  const sources = new Set<AudioBufferSourceNode>()
  let nextStart = 0
  let finished = false
  let stopped = false
  let ended = false
  let firstNotified = false

  const settle = () => {
    if (ended) return
    if (!stopped && !(finished && sources.size === 0)) return
    ended = true
    if (current === entry) current = null
    void context.close().catch(() => {})
    options.onEnd?.()
  }

  const entry: ActivePlayback = {
    stop: () => {
      if (stopped) return
      stopped = true
      for (const source of sources) {
        try {
          source.stop()
        } catch {
          // already ended
        }
        source.disconnect()
      }
      sources.clear()
      settle()
    },
  }
  current = entry

  const push = (pcmBase64: string, sampleRate: number) => {
    if (stopped || finished || !pcmBase64) return
    if (context.state === "suspended") void context.resume()

    const binary = atob(pcmBase64)
    const bytes = new Uint8Array(binary.length)
    for (let index = 0; index < binary.length; index += 1) {
      bytes[index] = binary.charCodeAt(index)
    }
    const frames = bytes.byteLength >> 1
    if (!frames) return
    const pcm = new Int16Array(bytes.buffer, bytes.byteOffset, frames)
    const samples = new Float32Array(frames)
    for (let index = 0; index < frames; index += 1) {
      samples[index] = pcm[index] / 32768
    }

    const buffer = context.createBuffer(1, frames, sampleRate)
    buffer.copyToChannel(samples, 0)
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(context.destination)
    const startAt = Math.max(context.currentTime + 0.06, nextStart)
    nextStart = startAt + buffer.duration
    sources.add(source)
    source.onended = () => {
      sources.delete(source)
      source.disconnect()
      settle()
    }
    source.start(startAt)
    if (!firstNotified) {
      firstNotified = true
      options.onFirstAudio?.()
    }
  }

  const finish = () => {
    if (stopped || finished) return
    finished = true
    settle()
  }

  return { push, finish, stop: entry.stop }
}

/** Records microphone audio with MediaRecorder (webm/opus in Chrome/Edge/Firefox). */
export function useRecorder() {
  const [recording, setRecording] = useState(false)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const supported = typeof window !== "undefined" && "MediaRecorder" in window && !!navigator.mediaDevices

  const start = useCallback(async (onDone: (audio: Blob) => void) => {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    const recorder = new MediaRecorder(stream)
    const chunks: BlobPart[] = []
    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data)
    }
    recorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop())
      setRecording(false)
      recorderRef.current = null
      if (chunks.length) onDone(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }))
    }
    recorderRef.current = recorder
    recorder.start()
    setRecording(true)
  }, [])

  const stop = useCallback(() => {
    if (recorderRef.current?.state === "recording") recorderRef.current.stop()
  }, [])

  // Release the microphone if the component unmounts mid-recording.
  useEffect(() => () => {
    const recorder = recorderRef.current
    if (recorder?.state === "recording") {
      recorder.onstop = null
      recorder.stop()
      recorder.stream.getTracks().forEach((t) => t.stop())
    }
  }, [])

  return { recording, supported, start, stop }
}
