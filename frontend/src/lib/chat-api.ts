import { api } from '@/lib/api'
import type { ChatMessage, CitationTable } from '@/lib/chat-message'

export interface ChatThread {
  id: string
  title: string | null
  createdAt: string
  updatedAt: string
}

export const chatApi = {
  list: (limit = 25, before?: ChatThread) => {
    const query = new URLSearchParams({ limit: String(limit) })
    if (before) {
      query.set('before_updated_at', before.updatedAt)
      query.set('before_id', before.id)
    }
    return api.get<ChatThread[]>(`/chat/threads?${query}`)
  },
  create: () => api.post<ChatThread>('/chat/threads', {}),
  rename: (threadId: string, title: string) => api.patch<ChatThread>(
    `/chat/threads/${encodeURIComponent(threadId)}`,
    { title },
  ),
  delete: (threadId: string) => api.delete<void>(`/chat/threads/${encodeURIComponent(threadId)}`),
  history: (threadId: string) => api.get<{ messages: ChatMessage[] }>(
    `/chat/threads/${encodeURIComponent(threadId)}/messages`,
  ),
  citationTable: (documentId: string, chunkId: string, quote: string, rowId?: number | null) => {
    const query = new URLSearchParams({ document_id: documentId, quote })
    if (rowId != null) query.set('row_id', String(rowId))
    return api.get<{ table: CitationTable | null }>(`/chat/citations/${encodeURIComponent(chunkId)}?${query}`)
  },
}
