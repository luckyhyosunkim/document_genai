import type { UIMessage } from 'ai'

import { api } from '@/lib/api'

export interface ChatThread {
  id: string
  title: string | null
  createdAt: string
  updatedAt: string
}

export const chatApi = {
  list: () => api.get<ChatThread[]>('/chat/threads'),
  create: () => api.post<ChatThread>('/chat/threads', {}),
  history: (threadId: string) => api.get<{ messages: UIMessage[] }>(
    `/chat/threads/${encodeURIComponent(threadId)}/messages`,
  ),
}
