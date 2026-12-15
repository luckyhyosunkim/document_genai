import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { ChatConversation } from '@/components/chat/ChatConversation'
import { ChatFailure } from '@/components/chat/ChatFailure'
import { ChatLoading } from '@/components/chat/ChatLoading'
import { ApiError } from '@/lib/api'
import { chatApi } from '@/lib/chat-api'
import type { ChatMessage } from '@/lib/chat-message'

export function ChatThread({ threadId, title, onSaved }: {
  threadId: string
  title: string
  onSaved: () => void
}) {
  const [initialMessages, setInitialMessages] = useState<ChatMessage[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [attempt, setAttempt] = useState(0)
  const unavailable = error instanceof ApiError && (error.status === 403 || error.status === 404)

  useEffect(() => {
    let active = true
    void chatApi.history(threadId).then(
      ({ messages }) => { if (active) setInitialMessages(messages) },
      (error: unknown) => { if (active) setError(error) },
    )
    return () => { active = false }
  }, [threadId, attempt])

  function retry() {
    setError(null)
    setAttempt((value) => value + 1)
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <header className="border-b px-4 py-4 md:px-6">
        <h1 className="truncate text-lg font-semibold tracking-tight">{unavailable ? 'Conversation unavailable' : title}</h1>
      </header>
      {error != null ? (
        <div className="mx-auto w-full max-w-3xl space-y-4 px-4 py-6 md:px-6">
          <ChatFailure error={error} fallback="Could not load the conversation." retry={unavailable ? undefined : retry} />
          <Link to="/chat" className="text-sm font-medium underline underline-offset-4">Back to conversations</Link>
        </div>
      ) : initialMessages === null ? (
        <div className="grid flex-1 place-items-center p-4">
          <ChatLoading label="Loading messages…" />
        </div>
      ) : (
        <ChatConversation threadId={threadId} initialMessages={initialMessages} onSaved={onSaved} />
      )}
    </section>
  )
}
