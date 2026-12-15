import { useEffect, useRef, useState } from 'react'
import { useChat } from '@ai-sdk/react'
import { generateId } from 'ai'

import { ChatComposer } from '@/components/chat/ChatComposer'
import { ChatFailure } from '@/components/chat/ChatFailure'
import { ChatLoading } from '@/components/chat/ChatLoading'
import { ChatTranscript } from '@/components/chat/ChatTranscript'
import { chatApi } from '@/lib/chat-api'
import { turnErrors, turnStages, type ChatMessage, type TurnError, type TurnStage } from '@/lib/chat-message'
import { createChatTransport } from '@/lib/chat-transport'

interface SubmittedMessage {
  id: string
  text: string
}

export function ChatConversation({ threadId, initialMessages, onSaved }: {
  threadId: string
  initialMessages: ChatMessage[]
  onSaved: () => void
}) {
  const [transport] = useState(createChatTransport)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [stage, setStage] = useState<TurnStage | null>(null)
  const [failureCode, setFailureCode] = useState<TurnError | null>(null)
  const [failure, setFailure] = useState<unknown>(null)
  const [unconfirmed, setUnconfirmed] = useState<SubmittedMessage | null>(null)
  const retry = useRef<SubmittedMessage | null>(null)
  const active = useRef(false)
  const sending = useRef(false)
  const receivedFinish = useRef(false)
  const streamError = useRef<unknown>(null)

  const { messages, sendMessage, status, stop, setMessages, clearError } = useChat<ChatMessage>({
    id: threadId,
    messages: initialMessages,
    transport,
    onData(part) {
      if (!active.current || !sending.current) return
      if (part.type === 'data-turn-status') setStage(part.data.stage)
      if (part.type === 'data-turn-error') setFailureCode(part.data.code)
    },
    onFinish({ isAbort, isDisconnect, isError, finishReason }) {
      receivedFinish.current = !isAbort && !isDisconnect && !isError && finishReason === 'stop'
    },
    onError(error) {
      streamError.current = error
    },
  })

  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
      void stop()
    }
  }, [stop])

  async function reconcile(message: SubmittedMessage, error: unknown) {
    const { messages: saved } = await chatApi.history(threadId)
    if (!active.current) return
    setMessages(saved)
    clearError()
    setUnconfirmed(null)

    const prior = saved.find((item) => item.id === message.id && item.role === 'user')
    const part = prior?.parts[0]
    if (prior?.parts.length === 1 && part?.type === 'text' && part.text === message.text) {
      setFailure(null)
      setFailureCode(null)
      onSaved()
      return
    }

    retry.current = prior ? null : message
    setDraft(message.text)
    setFailure(error)
  }

  async function checkHistory() {
    if (!unconfirmed || sending.current) return
    sending.current = true
    setBusy(true)
    try {
      await reconcile(unconfirmed, new Error('The message was not saved. You can send it again.'))
    } catch (error) {
      if (active.current) setFailure(error)
    } finally {
      sending.current = false
      if (active.current) setBusy(false)
    }
  }

  async function submit() {
    const text = draft.trim()
    if (!text || text.length > 8000 || unconfirmed || sending.current) return

    const message = retry.current?.text === text ? retry.current : { id: generateId(), text }
    retry.current = null
    sending.current = true
    receivedFinish.current = false
    streamError.current = null
    setDraft('')
    setFailure(null)
    setFailureCode(null)
    setStage(null)
    setBusy(true)

    try {
      try {
        await sendMessage({
          id: message.id,
          role: 'user',
          parts: [{ type: 'text', text }],
        })
      } catch (error) {
        streamError.current = error
      }

      if (!active.current) return
      setStage(null)
      if (receivedFinish.current) {
        onSaved()
        return
      }

      setUnconfirmed(message)
      setDraft(message.text)
      try {
        await reconcile(message, streamError.current ?? new Error('The stream ended before saving was confirmed.'))
      } catch (error) {
        if (active.current) setFailure(error)
      }
    } finally {
      sending.current = false
      if (active.current) {
        setStage(null)
        setBusy(false)
      }
    }
  }

  const loadingStatus = unconfirmed ? 'Checking saved history…'
    : stage ? turnStages[stage]
      : status === 'streaming' ? 'Receiving the saved reply…' : 'Starting your request…'

  return (
    <>
      <div className="relative flex min-h-0 flex-1 flex-col">
        <ChatTranscript messages={messages} onExample={setDraft} />
        {busy && (
          <div className="pointer-events-none absolute inset-0 z-10 grid place-items-center p-4">
            <ChatLoading label={loadingStatus} />
          </div>
        )}
      </div>
      {failure != null && (
        <div className="mx-auto w-full max-w-3xl px-4 md:px-6">
          <ChatFailure
            error={failure}
            fallback={unconfirmed ? 'Could not check whether your message was saved.'
              : failureCode ? turnErrors[failureCode] : 'Your message was not saved. You can send it again.'}
            retry={unconfirmed && !busy ? checkHistory : undefined}
            retryLabel="Check history"
          />
        </div>
      )}
      <ChatComposer draft={draft} busy={busy} blocked={unconfirmed !== null} setDraft={setDraft} submit={submit} stop={() => void stop()} />
    </>
  )
}
