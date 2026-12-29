import { AlertTriangle, Check } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useHealth, useHealthLlm } from "@/lib/api/health"

export function ModelStatus({ provider, showReady = false }: { provider?: string; showReady?: boolean }) {
  const backend = useHealth()
  const model = useHealthLlm(provider)
  const ready = backend.isSuccess && model.isSuccess && model.data.status === "ok"
  if (backend.isLoading || model.isLoading) return <p role="status" className="text-sm text-muted-foreground">Checking the language model…</p>
  if (ready) return showReady ? (
    <p role="status" className="flex items-center gap-2 text-sm"><Check className="size-4 text-green-500" /> {model.data?.provider} is ready</p>
  ) : null

  const name = model.data?.provider ?? provider
  const recovery = backend.isError
    ? "Open the ChatPG launcher, then check again."
    : name === "koboldcpp" || name === "ollama"
      ? `Start ${name === "koboldcpp" ? "KoboldCpp or the ChatPG launcher" : "Ollama"}, then check again.`
      : "Check the provider and model in Session settings, then check again."
  return (
    <div className="flex items-start gap-2 rounded-lg border border-gold/35 bg-gold/5 p-3 text-sm">
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-gold" />
      <div>
        <p role="status" className="font-medium">{backend.isError ? "ChatPG backend is offline" : "Language model is offline"}</p>
        <p className="text-muted-foreground">{recovery}</p>
        <Button className="mt-1 min-h-11" variant="outline" size="sm" disabled={backend.isFetching || model.isFetching} onClick={() => { void backend.refetch(); void model.refetch() }}>
          Check again
        </Button>
      </div>
    </div>
  )
}
