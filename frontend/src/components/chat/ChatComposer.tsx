import type { FormEvent } from 'react'
import { ArrowUp, Square } from 'lucide-react'

import { Button } from '@/components/ui/button'

export function ChatComposer({ draft, busy, blocked, status, setDraft, submit, stop }: {
  draft: string
  busy: boolean
  blocked: boolean
  status: string
  setDraft: (draft: string) => void
  submit: () => void
  stop: () => void
}) {
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    submit()
  }

  return (
    <form onSubmit={handleSubmit} className="mx-auto w-full max-w-3xl space-y-2 px-4 pt-2 pb-4 md:px-6">
      <label className="sr-only" htmlFor="chat-message">Message</label>
      <div className="flex items-end gap-2 rounded-xl border bg-card p-2 focus-within:ring-2 focus-within:ring-ring/40">
        <textarea
          id="chat-message"
          className="max-h-36 min-h-12 flex-1 resize-y bg-transparent px-2 py-2 text-sm outline-none"
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Write a message…"
          value={draft}
          maxLength={8000}
          rows={2}
          disabled={busy || blocked}
          required
        />
        <Button type={busy ? 'button' : 'submit'} onClick={busy ? stop : undefined} disabled={blocked || (!busy && !draft.trim())} aria-label={busy ? 'Stop generating' : 'Send message'}>
          {busy ? <Square aria-hidden className="size-3 fill-current" /> : <ArrowUp aria-hidden />}
          <span className="hidden sm:inline">{busy ? 'Stop' : 'Send'}</span>
        </Button>
      </div>
      <p role="status" aria-live="polite" className="min-h-5 text-xs text-muted-foreground">{status}</p>
    </form>
  )
}
