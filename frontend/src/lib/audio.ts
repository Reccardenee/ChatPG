import { useCallback, useEffect, useRef, useState } from "react"

/** Plays one audio clip at a time app-wide; starting a new clip stops the previous one. */
let current: { audio: HTMLAudioElement; url: string; stop: () => void } | null = null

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
