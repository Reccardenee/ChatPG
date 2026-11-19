import { toast } from "@/components/ui/toast"

export function errorText(err: unknown): string {
  if (err instanceof Error) return err.message
  return typeof err === "string" ? err : "Unexpected error"
}

export const notify = {
  error: (title: string, err?: unknown) =>
    toast.add({ title, description: err === undefined ? undefined : errorText(err), type: "error" }),
  success: (title: string, description?: string) => toast.add({ title, description, type: "success" }),
  info: (title: string, description?: string) => toast.add({ title, description, type: "info" }),
}
