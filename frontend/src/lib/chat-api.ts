import { api } from '@/lib/api'
import type { ChatMessage } from '@/lib/chat-message'

export interface ChatThread {
  id: string
  title: string | null
  createdAt: string
  updatedAt: string
}

export const chatApi = {
  list: () => api.get<ChatThread[]>('/chat/threads'),
  create: () => api.post<ChatThread>('/chat/threads', {}),
  history: (threadId: string) => api.get<{ messages: ChatMessage[] }>(
    `/chat/threads/${encodeURIComponent(threadId)}/messages`,
  ),
}
