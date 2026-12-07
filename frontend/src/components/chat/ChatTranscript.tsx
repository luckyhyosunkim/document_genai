import { useEffect, useRef } from 'react'
import { ChatCitation } from '@/components/chat/ChatCitation'
import { Button } from '@/components/ui/button'
import type { ChatMessage } from '@/lib/chat-message'

const examples = [
  'What were Apple’s iPhone and Services net sales in fiscal 2025?',
  'How did Google Cloud revenue change in fiscal 2024?',
  'What supply constraints did NVIDIA report?',
]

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
      className="flex min-h-0 flex-1 flex-col overflow-y-auto"
      ref={container}
      onScroll={(event) => {
        const { scrollTop, scrollHeight, clientHeight } = event.currentTarget
        follow.current = scrollHeight - scrollTop - clientHeight < 72
      }}
    >
      {messages.length === 0 ? (
        <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center px-4 py-10 md:px-6">
          <div className="max-w-2xl space-y-3">
            <p className="text-xs font-semibold tracking-widest text-primary">COMPANY FILINGS</p>
            <h2 className="text-3xl font-semibold tracking-tight sm:text-4xl">What would you like to research?</h2>
            <p className="max-w-xl text-sm leading-6 text-muted-foreground">Ask a question about the SEC filings. Answers include citations to the source passages.</p>
            <div className="flex flex-wrap gap-2 pt-3">
              {examples.map((example) => (
                <Button key={example} type="button" variant="outline" className="h-auto max-w-full justify-start rounded-full py-2 text-left whitespace-normal" onClick={() => onExample(example)}>
                  {example}
                </Button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <ol className="mx-auto max-w-3xl space-y-5 px-4 py-6 md:px-6">
          {messages.map((message) => (
            <li key={message.id} className={message.role === 'user' ? 'flex justify-end' : ''}>
              <article className={message.role === 'user' ? 'max-w-[85%] rounded-2xl bg-muted px-4 py-3 sm:max-w-[75%]' : 'max-w-full px-1 py-3'}>
                <h2 className="mb-1 text-xs font-semibold text-muted-foreground">
                  {message.role === 'user' ? 'You' : 'Assistant'}
                </h2>
                <p className="text-sm leading-7 whitespace-pre-wrap [overflow-wrap:anywhere]">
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
