import { FileText, Plus } from 'lucide-react'
import { NavLink } from 'react-router-dom'

import { ChatFailure } from '@/components/chat/ChatFailure'
import { Button } from '@/components/ui/button'
import type { ChatThread } from '@/lib/chat-api'
import { cn } from '@/lib/utils'

export function ChatSidebar({ threads, loading, listError, createError, creating, refresh, create }: {
  threads: ChatThread[]
  loading: boolean
  listError: unknown
  createError: unknown
  creating: boolean
  refresh: () => void
  create: () => void
}) {
  return (
    <aside className="flex min-h-0 max-h-[45svh] flex-col gap-4 border-b bg-sidebar p-4 text-sidebar-foreground md:max-h-none md:border-r md:border-b-0 md:p-5">
      <div className="flex items-center gap-2 text-sm font-semibold">
        <span className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
          <FileText aria-hidden className="size-4" />
        </span>
        Document GenAI
      </div>
      <Button className="h-9 justify-start" onClick={create} disabled={creating}>
        <Plus aria-hidden /> {creating ? 'Creating chat…' : 'New chat'}
      </Button>
      {createError != null && <ChatFailure error={createError} fallback="Could not create the chat." retry={create} />}
      <nav className="min-h-0 overflow-y-auto" aria-label="Past conversations">
        <h2 className="px-2 pb-2 text-xs font-medium text-muted-foreground">Past conversations</h2>
        {loading && <p className="px-2 text-sm text-muted-foreground" role="status">Loading conversations…</p>}
        {listError != null && <ChatFailure error={listError} fallback="Could not load conversations." retry={refresh} />}
        {!loading && listError == null && threads.length === 0 && (
          <p className="px-2 text-sm text-muted-foreground">No conversations yet.</p>
        )}
        <ul className="space-y-1">
          {threads.map((thread) => (
            <li key={thread.id}>
              <NavLink to={`/chat/${thread.id}`} className={({ isActive }) => cn(
                'block truncate rounded-md px-3 py-2 text-sm hover:bg-sidebar-accent',
                isActive && 'bg-sidebar-accent font-medium text-sidebar-accent-foreground',
              )}>
                {thread.title ?? 'Untitled chat'}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </aside>
  )
}
