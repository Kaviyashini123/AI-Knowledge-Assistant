import api from './api'

import type {
  DocumentListResponse,
  DocumentUploadResponse,
  DocumentDeleteResponse,
} from '../types/document'

export const MAX_FILE_SIZE = 10 * 1024 * 1024

export const ALLOWED_EXTENSIONS = [
  '.pdf',
  '.docx',
  '.txt',
]

export function validateDocument(
  file: File,
): string | null {
  const extension = file.name
    .slice(file.name.lastIndexOf('.'))
    .toLowerCase()

  if (!ALLOWED_EXTENSIONS.includes(extension)) {
    return 'Only PDF, DOCX and TXT files are supported.'
  }

  if (file.size === 0) {
    return 'The selected file is empty.'
  }

  if (file.size > MAX_FILE_SIZE) {
    return 'File size exceeds the 10 MB limit.'
  }

  return null
}

export async function getDocuments(
  signal?: AbortSignal,
): Promise<DocumentListResponse> {
  const response =
    await api.get<DocumentListResponse>(
      '/documents/',
      { signal },
    )

  return response.data
}

export async function uploadDocument(
  file: File,
  onProgress?: (progress: number) => void,
  signal?: AbortSignal,
): Promise<DocumentUploadResponse> {
  const validationError = validateDocument(file)

  if (validationError) {
    throw new Error(validationError)
  }

  const formData = new FormData()
  formData.append('file', file)

  const response =
    await api.post<DocumentUploadResponse>(
      '/documents/upload',
      formData,
      {
        signal,
        timeout: 300000,

        onUploadProgress: event => {
          if (event.total && onProgress) {
            const progress = Math.min(
              100,
              Math.round(
                (event.loaded / event.total) * 100,
              ),
            )

            onProgress(progress)
          }
        },
      },
    )

  return response.data
}

export async function deleteDocument(
  documentId: string,
): Promise<DocumentDeleteResponse> {
  const response =
    await api.delete<DocumentDeleteResponse>(
      `/documents/${encodeURIComponent(documentId)}`,
    )

  return response.data
}