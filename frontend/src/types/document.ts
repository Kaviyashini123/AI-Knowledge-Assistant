export interface KnowledgeDocument {
  document_id: string
  document_name: string
  total_chunks: number
}

export interface DocumentListResponse {
  total_documents: number
  total_chunks: number
  documents: KnowledgeDocument[]
}

export interface DocumentUploadResponse {
  message: string
  document_id: string
}

export interface DocumentDeleteResponse {
  message: string
  document_id: string
  deleted_chunks: number
}

export type UploadStatus =
  | 'pending'
  | 'uploading'
  | 'processing'
  | 'success'
  | 'error'

export interface UploadItem {
  id: string
  file: File
  progress: number
  status: UploadStatus
  error?: string
}