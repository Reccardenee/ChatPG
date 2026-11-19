import { Link, type ErrorComponentProps } from "@tanstack/react-router"
import { Button } from "@/components/ui/button"

export function NotFoundPage() {
  return (
    <div className="py-24 text-center space-y-3">
      <h1 className="text-2xl font-bold">Page not found</h1>
      <p className="text-muted-foreground text-sm">The page you are looking for does not exist.</p>
      <Link to="/" className="text-sm underline underline-offset-4">Back to the dashboard</Link>
    </div>
  )
}

export function ErrorPage({ error, reset }: ErrorComponentProps) {
  return (
    <div className="py-24 text-center space-y-3">
      <h1 className="text-2xl font-bold">Something went wrong</h1>
      <p className="text-muted-foreground text-sm">{error instanceof Error ? error.message : String(error)}</p>
      <Button variant="outline" onClick={reset}>Try again</Button>
    </div>
  )
}
