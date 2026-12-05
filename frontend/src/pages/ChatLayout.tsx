import { useCallback, useEffect, useRef, useState } from 'react'
import { Outlet, useNavigate } from 'react-router-dom'

import { ChatSidebar } from '@/components/chat/ChatSidebar'
import { SignOutButton } from '@/components/SignOutButton'
import { chatApi, type ChatThread } from '@/lib/chat-api'

export interface ChatLayoutContext {
  threads: ChatThread[]
  refresh: () => void
}

export function ChatLayout({ email }: { email?: string }) {
  const navigate = useNavigate()
  const [threads, setThreads] = useState<ChatThread[]>([])
  const [loading, setLoading] = useState(true)
  const [listError, setListError] = useState<unknown>(null)
  const [createError, setCreateError] = useState<unknown>(null)
  const [creating, setCreating] = useState(false)
  const active = useRef(false)
  const requestId = useRef(0)

  const refresh = useCallback(() => {
    const id = ++requestId.current
    void chatApi.list().then(
      (result) => {
        if (!active.current || id !== requestId.current) return
        setThreads(result)
        setListError(null)
        setLoading(false)
      },
      (error: unknown) => {
        if (!active.current || id !== requestId.current) return
        setListError(error)
        setLoading(false)
      },
    )
  }, [])

  useEffect(() => {
    active.current = true
    refresh()
    return () => {
      active.current = false
    }
  }, [refresh])

  async function create() {
    if (creating) return
    setCreating(true)
    setCreateError(null)
    try {
      const thread = await chatApi.create()
      if (!active.current) return
      setThreads((previous) => [thread, ...previous.filter(({ id }) => id !== thread.id)].slice(0, 25))
      refresh()
      void navigate(`/chat/${thread.id}`)
    } catch (error) {
      if (active.current) setCreateError(error)
    } finally {
      if (active.current) setCreating(false)
    }
  }

  return (
    <div className="grid min-h-svh grid-rows-[auto_1fr] md:h-svh md:grid-cols-[15.5rem_minmax(0,1fr)] md:grid-rows-1">
      <ChatSidebar {...{ threads, loading, listError, createError, creating, refresh, create }} />
      <main className="flex min-h-[55svh] min-w-0 flex-col md:min-h-0">
        <header className="flex min-h-14 items-center justify-end gap-3 border-b px-4 md:px-6">
          {email && <span className="min-w-0 truncate text-sm text-muted-foreground">{email}</span>}
          <SignOutButton />
        </header>
        <Outlet context={{ threads, refresh } satisfies ChatLayoutContext} />
      </main>
    </div>
  )
}
