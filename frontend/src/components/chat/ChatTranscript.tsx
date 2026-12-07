import { useEffect, useRef } from 'react'
import { ChatCitation } from '@/components/chat/ChatCitation'
import { Button } from '@/components/ui/button'
import type { ChatMessage } from '@/lib/chat-message'

const example = 'What were Apple’s iPhone and Services net sales in fiscal 2025?'

function messageContent(message: ChatMessage) {
  const text = message.parts.map((part) => part.type === 'text' ? part.text : '').join('')
  const citations = new Map(message.parts.flatMap((part) => part.type === 'data-citation'
    ? [[part.data.number, part.data] as const] : []))
  if (message.role !== 'assistant' || citations.size === 0) return text
  return text.split(/(\[\d+\])/).map((segment, index) => {
    const citation = index % 2 === 1 ? citations.get(Number(segment.slice(1, -1))) : undefined
    return citation ? <ChatCitation key={index} citation={citation} /> : segment
  })
}

export function ChatTranscript({ messages, onExample }: { messages: ChatMessage[]; onExample: (text: string) => void }) {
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
        <div className="mx-auto max-w-3xl space-y-3 px-4 py-8 md:px-6">
          <p className="text-sm text-muted-foreground">Ask a question about the SEC filings or try an example.</p>
          <Button type="button" variant="outline" className="h-auto max-w-full justify-start py-2 text-left whitespace-normal" onClick={() => onExample(example)}>
            {example}
          </Button>
        </div>
      ) : (
        <ol className="mx-auto max-w-3xl space-y-5 px-4 py-6 md:px-6">
          {messages.map((message) => (
            <li key={message.id} className={message.role === 'user' ? 'flex justify-end' : ''}>
              <article className={message.role === 'user' ? 'max-w-[85%] rounded-xl bg-muted px-4 py-3' : 'max-w-[85%] px-1 py-3'}>
                <h2 className="mb-1 text-xs font-semibold text-muted-foreground">
                  {message.role === 'user' ? 'You' : 'Assistant'}
                </h2>
                <p className="text-sm leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere]">
                  {messageContent(message)}
                </p>
              </article>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
