import { useEffect, useRef } from 'react'
import type { UIMessage } from 'ai'

export function ChatTranscript({ messages }: { messages: UIMessage[] }) {
  const container = useRef<HTMLDivElement>(null)
  const follow = useRef(true)

  useEffect(() => {
    if (follow.current && container.current) {
      container.current.scrollTop = container.current.scrollHeight
    }
  }, [messages])

  return (
    <div
      className="min-h-0 flex-1 overflow-y-auto"
      ref={container}
      onScroll={(event) => {
        const { scrollTop, scrollHeight, clientHeight } = event.currentTarget
        follow.current = scrollHeight - scrollTop - clientHeight < 72
      }}
    >
      {messages.length === 0 ? (
        <p className="mx-auto max-w-3xl px-4 py-8 text-sm text-muted-foreground md:px-6">
          Send a message to start this conversation.
        </p>
      ) : (
        <ol className="mx-auto max-w-3xl space-y-5 px-4 py-6 md:px-6">
          {messages.map((message) => (
            <li key={message.id} className={message.role === 'user' ? 'flex justify-end' : ''}>
              <article className={message.role === 'user' ? 'max-w-[85%] rounded-xl bg-muted px-4 py-3' : 'max-w-[85%] px-1 py-3'}>
                <h2 className="mb-1 text-xs font-semibold text-muted-foreground">
                  {message.role === 'user' ? 'You' : 'Assistant'}
                </h2>
                <p className="text-sm leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere]">
                  {message.parts.map((part) => part.type === 'text' ? part.text : '').join('')}
                </p>
              </article>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
