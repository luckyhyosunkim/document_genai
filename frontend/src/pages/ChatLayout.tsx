import { useCallback, useEffect, useRef, useState } from 'react'
import { Outlet, useNavigate } from 'react-router-dom'

import { ChatSidebar } from '@/components/chat/ChatSidebar'
import { SidebarInset, SidebarProvider, SidebarTrigger } from '@/components/ui/sidebar'
import { chatApi, type ChatThread } from '@/lib/chat-api'

export interface ChatLayoutContext {
  threads: ChatThread[]
  refresh: () => void
}

const PAGE_SIZE = 25

export function ChatLayout({ email }: { email?: string }) {
  const navigate = useNavigate()
  const [threads, setThreads] = useState<ChatThread[]>([])
  const [sidebarOpen, setSidebarOpen] = useState(() => localStorage.getItem('chat-sidebar-open') !== 'false')
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [loading, setLoading] = useState(true)
  const [listError, setListError] = useState<unknown>(null)
  const [createError, setCreateError] = useState<unknown>(null)
  const [creating, setCreating] = useState(false)
  const active = useRef(false)
  const requestId = useRef(0)

  const refresh = useCallback(() => {
    const id = ++requestId.current
    void chatApi.list(PAGE_SIZE).then(
      (result) => {
        if (!active.current || id !== requestId.current) return
        setThreads((previous) => [...result, ...previous.filter(({ id: threadId }) => !result.some(({ id: loadedId }) => loadedId === threadId))])
        setHasMore(result.length === PAGE_SIZE)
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
    return () => { active.current = false }
  }, [refresh])

  async function create() {
    if (creating) return
    setCreating(true)
    setCreateError(null)
    try {
      const thread = await chatApi.create()
      if (!active.current) return
      setThreads((previous) => [thread, ...previous.filter(({ id }) => id !== thread.id)])
      refresh()
      void navigate(`/chat/${thread.id}`)
    } catch (error) {
      if (active.current) setCreateError(error)
    } finally {
      if (active.current) setCreating(false)
    }
  }

  async function loadMore() {
    if (loadingMore || !hasMore) return
    setLoadingMore(true)
    setListError(null)
    try {
      const result = await chatApi.list(PAGE_SIZE, threads.at(-1))
      if (!active.current) return
      setThreads((previous) => [...previous, ...result.filter(({ id }) => !previous.some((item) => item.id === id))])
      setHasMore(result.length === PAGE_SIZE)
    } catch (error) {
      if (active.current) setListError(error)
    } finally {
      if (active.current) setLoadingMore(false)
    }
  }

  return (
    <SidebarProvider open={sidebarOpen} onOpenChange={(open) => {
      setSidebarOpen(open)
      localStorage.setItem('chat-sidebar-open', String(open))
    }}>
      <ChatSidebar
        threads={threads}
        loading={loading}
        hasMore={hasMore}
        listError={listError}
        createError={createError}
        creating={creating}
        email={email}
        refresh={refresh}
        create={create}
        loadingMore={loadingMore}
        loadMore={() => void loadMore()}
      />
      <SidebarInset className="min-h-svh overflow-hidden md:h-svh md:min-h-0">
        <header className="flex h-14 shrink-0 items-center justify-between border-b bg-background/90 px-3 backdrop-blur md:px-5">
          <div className="flex min-w-0 items-center gap-2">
            <SidebarTrigger aria-label="Toggle conversation sidebar" />
            <span className="truncate text-sm font-medium text-muted-foreground">SEC filing research</span>
          </div>
        </header>
        <div className="flex min-h-0 flex-1 flex-col">
          <Outlet context={{ threads, refresh } satisfies ChatLayoutContext} />
        </div>
      </SidebarInset>
    </SidebarProvider>
  )
}
