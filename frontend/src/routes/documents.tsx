import { useState } from "react"
import {
  useCreateDocument,
  useDeleteDocument,
  useDocument,
  useDocuments,
  usePreviewDocument,
  usePreviewDocumentUpload,
  useUploadDocument,
} from "@/lib/api/documents"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { CharacterSelect } from "@/components/character-select"
import { EmptyState } from "@/components/empty-state"
import { useConfirm } from "@/components/confirm-dialog"
import { BookMarked, Eye, FileText, Plus, ScrollText, Trash2, Upload, Users } from "lucide-react"
import type { DocumentPreview, DocumentSummary } from "@/types/api"

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function Documents() {
  const [charId, setCharId] = useState("")
  const [showCreate, setShowCreate] = useState(false)
  const [viewId, setViewId] = useState<string | null>(null)
  const { data: documents, isLoading } = useDocuments(charId || undefined)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h1 className="text-3xl font-bold">Lorebook</h1>
          <p className="text-muted-foreground text-sm">
            Upload setting notes and reference documents; relevant excerpts are recalled during chat.
          </p>
        </div>
        <Dialog open={showCreate} onOpenChange={setShowCreate}>
          <DialogTrigger disabled={!charId} render={<Button />}>
            <Plus className="size-4 mr-2" /> Add Document
          </DialogTrigger>
          <DialogContent className="sm:max-w-2xl">
            <DialogHeader>
              <DialogTitle>Add Document</DialogTitle>
            </DialogHeader>
            {charId && (
              <AddDocumentForm
                characterId={charId}
                onDone={() => setShowCreate(false)}
              />
            )}
          </DialogContent>
        </Dialog>
      </div>

      <CharacterSelect
        value={charId}
        onChange={(id) => {
          setCharId(id)
          setViewId(null)
        }}
      />

      {!charId ? (
        <EmptyState
          icon={Users}
          title="Select a character to view their lorebook"
          description="Documents belong to one character and are only retrieved for that character's turns."
        />
      ) : isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : documents && documents.length > 0 ? (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">
            {documents.length} {documents.length === 1 ? "document" : "documents"}
          </p>
          {documents.map((document) => (
            <DocumentCard
              key={document.id}
              document={document}
              onView={() => setViewId(document.id)}
            />
          ))}
        </div>
      ) : (
        <EmptyState
          icon={BookMarked}
          title="No documents yet."
          description="Paste lore or upload a .txt, .md or .pdf file. The original text is chunked, embedded, and cited by locator when recalled."
        />
      )}

      <DocumentDetailDialog
        documentId={viewId}
        onClose={() => setViewId(null)}
      />
    </div>
  )
}

function DocumentCard({
  document,
  onView,
}: {
  document: DocumentSummary
  onView: () => void
}) {
  const del = useDeleteDocument()
  const confirm = useConfirm()

  const handleDelete = async () => {
    const ok = await confirm({
      title: "Delete this document?",
      description: `${document.title} and its ${document.chunk_count} chunks will be removed from retrieval.`,
      confirmLabel: "Delete",
      destructive: true,
    })
    if (ok) del.mutate(document.id)
  }

  const kindLabel =
    document.source_kind === "upload"
      ? document.source_mime === "application/pdf"
        ? "PDF"
        : "File"
      : "Pasted"

  return (
    <Card data-testid="document-card" className="py-0">
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <Badge variant="outline" className="gap-1 text-xs">
                <FileText className="size-3 text-gold" /> {kindLabel}
              </Badge>
              {document.secret && (
                <Badge variant="outline" className="text-[10px]">private</Badge>
              )}
              <span className="font-medium">{document.title}</span>
            </div>
            <p className="text-sm text-muted-foreground mt-1 truncate">
              {document.source_kind === "upload" ? document.source_name : "Pasted text"}
              {document.page_count ? ` · ${document.page_count} pages` : ""}
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              {document.chunk_count} {document.chunk_count === 1 ? "chunk" : "chunks"} ·{" "}
              {document.content_chars.toLocaleString()} characters
            </p>
          </div>
          <div className="flex gap-1 shrink-0">
            <Button variant="ghost" size="icon" className="size-7" onClick={onView} aria-label="View document">
              <Eye className="size-3" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="size-7"
              onClick={handleDelete}
              disabled={del.isPending}
              aria-label="Delete document"
            >
              <Trash2 className="size-3 text-destructive" />
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function AddDocumentForm({
  characterId,
  onDone,
}: {
  characterId: string
  onDone: () => void
}) {
  const create = useCreateDocument()
  const upload = useUploadDocument()
  const previewText = usePreviewDocument()
  const previewUpload = usePreviewDocumentUpload()
  const [mode, setMode] = useState<"paste" | "upload">("paste")
  const [title, setTitle] = useState("")
  const [text, setText] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [secret, setSecret] = useState(false)
  const [preview, setPreview] = useState<DocumentPreview | null>(null)

  const pending = create.isPending || upload.isPending
  const previewing = previewText.isPending || previewUpload.isPending
  const canPreview = mode === "paste" ? text.trim().length > 0 : !!file
  const canSave = canPreview

  const changeMode = (value: string | null) => {
    if (!value) return
    setMode(value as "paste" | "upload")
    setPreview(null)
  }

  const handlePreview = async () => {
    try {
      const result =
        mode === "paste"
          ? await previewText.mutateAsync({ title: title.trim(), text })
          : await previewUpload.mutateAsync(file!)
      setPreview(result)
    } catch {
      // reported by the global mutation error handler
    }
  }

  const handleSave = async () => {
    try {
      if (mode === "paste") {
        await create.mutateAsync({
          characterId,
          data: { title: title.trim() || undefined, text, secret },
        })
      } else {
        await upload.mutateAsync({ characterId, file: file!, title: title.trim(), secret })
      }
      onDone()
    } catch {
      // reported by the global mutation error handler; keep the form open
    }
  }

  return (
    <div className="space-y-4">
      <Tabs value={mode} onValueChange={changeMode}>
        <TabsList className="w-full">
          <TabsTrigger value="paste" className="gap-1.5">
            <ScrollText className="size-3.5" /> Paste text
          </TabsTrigger>
          <TabsTrigger value="upload" className="gap-1.5">
            <Upload className="size-3.5" /> Upload file
          </TabsTrigger>
        </TabsList>

        <TabsContent value="paste" className="mt-3">
          <Textarea
            value={text}
            onChange={(event) => {
              setText(event.target.value)
              setPreview(null)
            }}
            placeholder="Paste setting notes, a character bible, house rules..."
            aria-label="Document text"
            className="min-h-40"
          />
        </TabsContent>

        <TabsContent value="upload" className="mt-3 space-y-2">
          <Input
            type="file"
            accept=".txt,.md,.markdown,.pdf,text/plain,text/markdown,application/pdf"
            aria-label="Document file"
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null)
              setPreview(null)
            }}
          />
          <p className="text-xs text-muted-foreground">
            Plain text, Markdown or text-based PDF. Scanned PDFs need OCR first. Max 10 MB.
          </p>
        </TabsContent>
      </Tabs>

      <Input
        value={title}
        onChange={(event) => {
          setTitle(event.target.value)
          setPreview(null)
        }}
        placeholder="Title (optional)"
        aria-label="Document title"
      />

      <label className="flex items-center justify-between gap-3 text-xs">
        <span>Private (known, not revealed to the player)</span>
        <Switch checked={secret} onCheckedChange={setSecret} aria-label="Private document" />
      </label>

      {preview && (
        <div className="rounded-lg border border-border bg-muted/30 p-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-medium">
              {preview.chunk_count} {preview.chunk_count === 1 ? "chunk" : "chunks"} ·{" "}
              {preview.content_chars.toLocaleString()} characters
            </p>
            <Button variant="ghost" size="sm" onClick={() => setPreview(null)}>
              Clear
            </Button>
          </div>
          <div className="max-h-52 space-y-2 overflow-y-auto pr-1">
            {preview.chunks.slice(0, 8).map((chunk) => (
              <div key={chunk.index} className="rounded border border-border bg-card p-2">
                <p className="text-xs text-muted-foreground">
                  #{chunk.index + 1} · {chunk.locator} · ~{chunk.tokens} tokens
                </p>
                <p className="text-sm mt-1 whitespace-pre-wrap line-clamp-4">{chunk.text}</p>
              </div>
            ))}
            {preview.chunks.length > 8 && (
              <p className="text-xs text-muted-foreground">
                …and {preview.chunks.length - 8} more chunks
              </p>
            )}
          </div>
        </div>
      )}

      <div className="flex gap-2">
        <Button variant="outline" onClick={handlePreview} disabled={!canPreview || previewing || pending}>
          {previewing ? "Previewing…" : "Preview chunks"}
        </Button>
        <Button onClick={handleSave} disabled={!canSave || pending}>
          {pending ? "Saving…" : "Save document"}
        </Button>
        <Button variant="ghost" onClick={onDone} disabled={pending}>
          Cancel
        </Button>
      </div>
    </div>
  )
}

function DocumentDetailDialog({
  documentId,
  onClose,
}: {
  documentId: string | null
  onClose: () => void
}) {
  const { data: document, isLoading } = useDocument(documentId ?? undefined)

  return (
    <Dialog open={!!documentId} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{document?.title ?? "Document"}</DialogTitle>
        </DialogHeader>
        {isLoading || !document ? (
          <Skeleton className="h-40 w-full" />
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
              <Badge variant="outline">{document.chunk_count} chunks</Badge>
              {document.page_count ? <Badge variant="outline">{document.page_count} pages</Badge> : null}
              <Badge variant="outline">{document.source_kind === "upload" ? "Upload" : "Paste"}</Badge>
              {document.secret ? <Badge variant="outline">private</Badge> : null}
              {document.sources[0] ? (
                <span className="self-center">
                  {document.source_name} · {formatBytes(document.sources[0].byte_size)}
                </span>
              ) : null}
            </div>
            <div className="max-h-[60vh] space-y-2 overflow-y-auto pr-1">
              {document.chunks.map((chunk) => (
                <div key={chunk.id} className="rounded-lg border border-border p-3">
                  <p className="text-xs text-muted-foreground">
                    #{chunk.chunk_index + 1} · {chunk.locator}
                  </p>
                  <p className="text-sm mt-1 whitespace-pre-wrap">{chunk.text}</p>
                </div>
              ))}
            </div>
            <div className="flex justify-end">
              <Button variant="outline" onClick={onClose}>
                Done
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
