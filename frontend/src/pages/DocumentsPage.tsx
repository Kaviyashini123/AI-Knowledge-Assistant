import { useEffect, useRef, useState } from 'react'

import {
  Database,
  Files,
  FileText,
  FileUp,
  UploadCloud,
  Search,
  RefreshCw,
  Trash2,
  CheckCircle2,
  AlertCircle,
  LoaderCircle,
  X,
} from 'lucide-react'

import {
  getDocuments,
  uploadDocument,
  deleteDocument,
  validateDocument,
} from '../services/documentService'

import { getApiError } from '../services/api'

import type {
  DocumentListResponse,
  UploadItem,
} from '../types/document'

export default function DocumentsPage() {
  const [data, setData] =
    useState<DocumentListResponse | null>(null)

  const [uploads, setUploads] =
    useState<UploadItem[]>([])

  const [isLoading, setIsLoading] = useState(true)
  const [isUploading, setIsUploading] = useState(false)
  const [isDragging, setIsDragging] = useState(false)

  const [deletingId, setDeletingId] =
    useState<string | null>(null)

  const [search, setSearch] = useState('')
  const [error, setError] = useState('')

  const inputRef = useRef<HTMLInputElement>(null)
  const operationRef = useRef(false)
  const refreshVersion = useRef(0)

  const isBusy = isUploading || deletingId !== null

  async function refreshDocuments() {
    const version = ++refreshVersion.current

    setIsLoading(true)
    setError('')

    try {
      const response = await getDocuments()

      if (version === refreshVersion.current) {
        setData(response)
      }

    } catch (requestError) {
      if (version === refreshVersion.current) {
        setError(getApiError(requestError))
      }

    } finally {
      if (version === refreshVersion.current) {
        setIsLoading(false)
      }
    }
  }

  useEffect(() => {
    void refreshDocuments()

    return () => {
      refreshVersion.current += 1
    }
  }, [])

  function updateUpload(
    id: string,
    changes: Partial<UploadItem>,
  ) {
    setUploads(previous =>
      previous.map(item =>
        item.id === id
          ? { ...item, ...changes }
          : item,
      ),
    )
  }

  async function handleFiles(files: File[]) {
    if (!files.length || operationRef.current) return

    operationRef.current = true
    setIsUploading(true)
    setError('')

    const items: UploadItem[] = files.map(file => {
      const validationError = validateDocument(file)

      return {
        id: crypto.randomUUID(),
        file,
        progress: 0,
        status: validationError ? 'error' : 'pending',
        error: validationError ?? undefined,
      }
    })

    setUploads(previous => [...previous, ...items])

    try {
      for (const item of items) {
        if (item.status === 'error') continue

        updateUpload(item.id, {
          status: 'uploading',
        })

        try {
          await uploadDocument(
            item.file,
            progress => {
              updateUpload(item.id, {
                progress,
                status:
                  progress === 100
                    ? 'processing'
                    : 'uploading',
              })
            },
          )

          updateUpload(item.id, {
            progress: 100,
            status: 'success',
          })

        } catch (requestError) {
          updateUpload(item.id, {
            status: 'error',
            error: getApiError(requestError),
          })
        }
      }

      await refreshDocuments()

    } finally {
      setIsUploading(false)
      operationRef.current = false
    }
  }

  async function handleDelete(
    documentId: string,
    documentName: string,
  ) {
    if (operationRef.current) return

    const confirmed = window.confirm(
      `Delete "${documentName}" and its indexed chunks? This cannot be undone.`,
    )

    if (!confirmed) return

    operationRef.current = true
    setDeletingId(documentId)
    setError('')

    try {
      await deleteDocument(documentId)
      await refreshDocuments()

    } catch (requestError) {
      setError(getApiError(requestError))

    } finally {
      setDeletingId(null)
      operationRef.current = false
    }
  }

  const filteredDocuments =
    (data?.documents ?? []).filter(document =>
      document.document_name
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
    )

  const stats = [
    {
      label: 'Total documents',
      value: data?.total_documents ?? '—',
      icon: Files,
    },
    {
      label: 'Indexed chunks',
      value: data?.total_chunks ?? '—',
      icon: Database,
    },
    {
      label: 'Supported formats',
      value: 3,
      icon: FileText,
    },
  ]

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">

      <div className="mx-auto max-w-6xl space-y-7 px-5 py-7 md:px-8">

        {/* Page heading */}

        <div className="flex flex-wrap items-center justify-between gap-4">

          <div>
            <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
              Knowledge Base
            </h1>

            <p className="mt-2 text-sm text-[var(--text-secondary)]">
              Upload, organize and manage your AI knowledge sources.
            </p>
          </div>

          <button
            onClick={() => inputRef.current?.click()}
            disabled={isBusy}
            className="flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-3 text-sm font-medium text-white transition hover:bg-violet-500 disabled:opacity-50"
          >
            <FileUp size={18} />
            Upload documents
          </button>

        </div>

        {/* Statistics */}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">

          {stats.map(({ label, value, icon: Icon }) => (
            <div
              key={label}
              className="rounded-2xl border border-[var(--border)] bg-[var(--sidebar)] p-5"
            >
              <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
                <Icon size={21} />
              </div>

              <p className="text-3xl font-bold">
                {value}
              </p>

              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                {label}
              </p>
            </div>
          ))}

        </div>

        {/* Hidden file input */}

        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.docx,.txt"
          multiple
          className="hidden"
          onChange={event => {
            const files = Array.from(
              event.target.files ?? [],
            )

            event.target.value = ''

            void handleFiles(files)
          }}
        />

        {/* Drag and drop */}

        <div
          onDragOver={event => {
            event.preventDefault()

            if (!isBusy) setIsDragging(true)
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={event => {
            event.preventDefault()
            setIsDragging(false)

            void handleFiles(
              Array.from(event.dataTransfer.files),
            )
          }}
          className={`rounded-2xl border-2 border-dashed px-5 py-10 text-center transition ${
            isDragging
              ? 'border-violet-500 bg-[var(--accent-soft)]'
              : 'border-[var(--border)] bg-[var(--sidebar)]'
          }`}
        >

          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
            <UploadCloud size={32} />
          </div>

          <h2 className="text-lg font-semibold">
            Drag and drop your documents here
          </h2>

          <p className="mt-2 text-sm text-[var(--text-secondary)]">
            PDF, DOCX and TXT files
          </p>

          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Maximum 10 MB per file
          </p>

          <button
            onClick={() => inputRef.current?.click()}
            disabled={isBusy}
            className="mt-5 rounded-xl bg-[var(--accent-soft)] px-5 py-2.5 text-sm font-medium text-[var(--accent-text)] transition hover:opacity-80 disabled:opacity-40"
          >
            Browse files
          </button>

        </div>

        {/* Upload queue */}

        {uploads.length > 0 && (
          <section className="space-y-3">

            <div className="flex items-center justify-between">

              <h2 className="font-semibold">
                Upload activity
              </h2>

              <button
                disabled={isUploading}
                onClick={() => setUploads([])}
                className="text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] disabled:opacity-40"
              >
                Clear activity
              </button>

            </div>

            {uploads.map(item => (
              <div
                key={item.id}
                className="rounded-xl border border-[var(--border)] bg-[var(--sidebar)] p-4"
              >

                <div className="flex items-center gap-3">

                  <FileText
                    size={20}
                    className="shrink-0 text-[var(--accent-text)]"
                  />

                  <div className="min-w-0 flex-1">

                    <p className="truncate text-sm font-medium">
                      {item.file.name}
                    </p>

                    <p className="mt-1 text-xs text-[var(--text-secondary)]">
                      {(item.file.size / 1024).toFixed(1)} KB
                    </p>

                  </div>

                  {item.status === 'success' ? (
                    <CheckCircle2
                      size={20}
                      className="text-emerald-500"
                    />
                  ) : item.status === 'error' ? (
                    <AlertCircle
                      size={20}
                      className="text-red-500"
                    />
                  ) : item.status === 'pending' ? (
                    <span className="text-xs text-[var(--text-secondary)]">
                      Queued
                    </span>
                  ) : (
                    <LoaderCircle
                      size={20}
                      className="animate-spin text-violet-500"
                    />
                  )}

                </div>

                {item.status === 'uploading' && (
                  <div className="mt-3">

                    <div className="h-1.5 overflow-hidden rounded-full bg-[var(--surface-hover)]">
                      <div
                        className="h-full rounded-full bg-violet-500 transition-all"
                        style={{ width: `${item.progress}%` }}
                      />
                    </div>

                    <p className="mt-2 text-xs text-[var(--text-secondary)]">
                      Uploading... {item.progress}%
                    </p>

                  </div>
                )}

                {item.status === 'processing' && (
                  <p className="mt-3 text-xs text-[var(--accent-text)]">
                    Processing document and generating embeddings...
                  </p>
                )}

                {item.status === 'success' && (
                  <p className="mt-3 text-xs text-emerald-500">
                    Successfully indexed
                  </p>
                )}

                {item.status === 'error' && (
                  <p role="alert" className="mt-3 text-xs text-red-500">
                    {item.error}
                  </p>
                )}

              </div>
            ))}

          </section>
        )}

        {/* API errors */}

        {error && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-500"
          >
            <AlertCircle size={18} className="shrink-0" />

            <p className="flex-1">{error}</p>

            <button
              onClick={() => setError('')}
              aria-label="Dismiss error"
            >
              <X size={17} />
            </button>
          </div>
        )}

        {/* Document list */}

        <section className="space-y-4">

          <div className="flex flex-wrap items-center justify-between gap-3">

            <div>
              <h2 className="text-lg font-semibold">
                Your documents
              </h2>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Documents available for AI retrieval
              </p>
            </div>

            <button
              onClick={() => void refreshDocuments()}
              disabled={isLoading || isBusy}
              aria-label="Refresh documents"
              className="rounded-lg border border-[var(--border)] p-2.5 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] disabled:opacity-40"
            >
              <RefreshCw
                size={17}
                className={isLoading ? 'animate-spin' : ''}
              />
            </button>

          </div>

          {/* Search */}

          <div className="flex items-center gap-3 rounded-xl border border-[var(--border)] bg-[var(--sidebar)] px-4 py-3">

            <Search
              size={18}
              className="text-[var(--text-secondary)]"
            />

            <input
              value={search}
              onChange={event => setSearch(event.target.value)}
              placeholder="Search documents..."
              aria-label="Search documents"
              className="min-w-0 flex-1 bg-transparent text-sm outline-none"
            />

            {search && (
              <button
                onClick={() => setSearch('')}
                aria-label="Clear search"
              >
                <X size={16} />
              </button>
            )}

          </div>

          {/* Loading state */}

          {isLoading && !data && (
            <div className="flex items-center justify-center gap-3 py-12 text-sm text-[var(--text-secondary)]">
              <LoaderCircle
                size={20}
                className="animate-spin text-violet-500"
              />
              Loading documents...
            </div>
          )}

          {/* Empty state */}

          {!isLoading &&
            data &&
            filteredDocuments.length === 0 && (
              <div className="rounded-2xl border border-dashed border-[var(--border)] py-12 text-center">

                <Files
                  size={32}
                  className="mx-auto mb-3 text-[var(--text-secondary)]"
                />

                <p className="text-sm font-medium">
                  {search
                    ? 'No matching documents'
                    : 'Your knowledge base is empty'}
                </p>

                <p className="mt-2 text-xs text-[var(--text-secondary)]">
                  {search
                    ? 'Try a different search term.'
                    : 'Upload a document to get started.'}
                </p>

              </div>
            )}

          {/* Document cards */}

          <div className="space-y-3">

            {filteredDocuments.map(document => (
              <div
                key={document.document_id}
                className="flex items-center gap-4 rounded-xl border border-[var(--border)] bg-[var(--sidebar)] p-4 transition hover:border-violet-500/40"
              >

                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
                  <FileText size={23} />
                </div>

                <div className="min-w-0 flex-1">

                  <p
                    title={document.document_name}
                    className="truncate text-sm font-medium"
                  >
                    {document.document_name}
                  </p>

                  <p className="mt-1 text-xs text-[var(--text-secondary)]">
                    {document.total_chunks} indexed{' '}
                    {document.total_chunks === 1
                      ? 'chunk'
                      : 'chunks'}
                  </p>

                </div>

                <div className="hidden items-center gap-1.5 rounded-full bg-emerald-500/10 px-3 py-1.5 text-xs text-emerald-500 sm:flex">
                  <CheckCircle2 size={13} />
                  Indexed
                </div>

                <button
                  disabled={isBusy || isLoading}
                  onClick={() =>
                    void handleDelete(
                      document.document_id,
                      document.document_name,
                    )
                  }
                  aria-label={`Delete ${document.document_name}`}
                  className="rounded-lg p-2.5 text-[var(--text-secondary)] transition hover:bg-red-500/10 hover:text-red-500 disabled:opacity-40"
                >
                  {deletingId === document.document_id ? (
                    <LoaderCircle
                      size={18}
                      className="animate-spin"
                    />
                  ) : (
                    <Trash2 size={18} />
                  )}
                </button>

              </div>
            ))}

          </div>

        </section>

        {/* Footer */}

        <p className="pb-4 text-center text-xs text-[var(--text-secondary)]">
          Powered by Gemini Embeddings and ChromaDB
        </p>

      </div>
    </div>
  )
}