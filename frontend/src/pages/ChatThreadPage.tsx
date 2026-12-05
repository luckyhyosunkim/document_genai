import { Navigate, useOutletContext, useParams } from 'react-router-dom'

import { ChatThread } from '@/components/chat/ChatThread'
import type { ChatLayoutContext } from '@/pages/ChatLayout'

export function ChatThreadPage() {
  const { threadId } = useParams()
  const { threads, refresh } = useOutletContext<ChatLayoutContext>()
  if (!threadId) return <Navigate to="/chat" replace />

  const title = threads.find(({ id }) => id === threadId)?.title ?? 'Untitled chat'
  return <ChatThread key={threadId} threadId={threadId} title={title} onSaved={refresh} />
}
