import { Check, FileText, MessagesSquare, Pencil, Plus, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

import { ChatFailure } from '@/components/chat/ChatFailure'
import { UserMenu } from '@/components/UserMenu'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from '@/components/ui/sidebar'
import type { ChatThread } from '@/lib/chat-api'

export function ChatSidebar({ threads, loading, hasMore, loadingMore, listError, createError, creating, email, refresh, create, loadMore, renameThread, deleteThread }: {
  threads: ChatThread[]
  loading: boolean
  hasMore: boolean
  loadingMore: boolean
  listError: unknown
  createError: unknown
  creating: boolean
  email?: string
  refresh: () => void
  create: () => void
  loadMore: () => void
  renameThread: (threadId: string, title: string) => Promise<void>
  deleteThread: (threadId: string) => Promise<void>
}) {
  const location = useLocation()
  const [editingId, setEditingId] = useState<string | null>(null)
  const [draftTitle, setDraftTitle] = useState('')
  const [savingId, setSavingId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [actionError, setActionError] = useState<unknown>(null)

  async function saveTitle(threadId: string) {
    const title = draftTitle.trim()
    if (!title || savingId) return
    setSavingId(threadId)
    setActionError(null)
    try {
      await renameThread(threadId, title)
      setEditingId(null)
    } catch (error) {
      setActionError(error)
    } finally {
      setSavingId(null)
    }
  }

  async function removeThread(threadId: string, title: string) {
    if (!window.confirm(`Delete “${title}” and all of its messages? This cannot be undone.`)) return
    setDeletingId(threadId)
    setActionError(null)
    try {
      await deleteThread(threadId)
    } catch (error) {
      setActionError(error)
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <Sidebar collapsible="icon" className="border-sidebar-border">
      <SidebarHeader className="gap-4 p-3">
        <NavLink to="/chat" className="flex h-9 items-center gap-2 overflow-hidden px-1 text-sm font-semibold" aria-label="Document GenAI home">
          <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-primary text-primary-foreground">
            <FileText aria-hidden className="size-4" />
          </span>
          <span className="truncate group-data-[collapsible=icon]:hidden">Document GenAI</span>
        </NavLink>
        <Button className="h-9 justify-start group-data-[collapsible=icon]:size-9 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:p-0" onClick={create} disabled={creating} aria-label="New chat">
          <Plus aria-hidden />
          <span className="group-data-[collapsible=icon]:hidden">{creating ? 'Creating chat…' : 'New chat'}</span>
        </Button>
        {createError != null && <div className="group-data-[collapsible=icon]:hidden"><ChatFailure error={createError} fallback="Could not create the chat." retry={create} /></div>}
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Recent conversations</SidebarGroupLabel>
          <SidebarGroupContent>
            {loading && <p className="px-2 py-2 text-xs text-muted-foreground group-data-[collapsible=icon]:hidden" role="status">Loading conversations…</p>}
            {listError != null && <div className="group-data-[collapsible=icon]:hidden"><ChatFailure error={listError} fallback="Could not load conversations." retry={refresh} /></div>}
            {actionError != null && <div className="group-data-[collapsible=icon]:hidden"><ChatFailure error={actionError} fallback="Could not update this conversation." /></div>}
            {!loading && listError == null && threads.length === 0 && (
              <p className="px-2 py-2 text-xs text-muted-foreground group-data-[collapsible=icon]:hidden">Your research conversations will appear here.</p>
            )}
            <SidebarMenu aria-label="Past conversations">
              {threads.map((thread) => (
                <SidebarMenuItem key={thread.id}>
                  {editingId === thread.id ? (
                    <form className="flex h-8 items-center gap-1" onSubmit={(event) => { event.preventDefault(); void saveTitle(thread.id) }}>
                      <Input autoFocus aria-label="Conversation title" maxLength={120} value={draftTitle} onChange={(event) => setDraftTitle(event.target.value)} onKeyDown={(event) => { if (event.key === 'Escape') setEditingId(null) }} />
                      <Button type="submit" variant="ghost" size="icon-xs" aria-label="Save conversation title" disabled={!draftTitle.trim() || savingId === thread.id}><Check aria-hidden /></Button>
                      <Button type="button" variant="ghost" size="icon-xs" aria-label="Cancel editing title" onClick={() => setEditingId(null)} disabled={savingId === thread.id}><X aria-hidden /></Button>
                    </form>
                  ) : (
                    <>
                      <SidebarMenuButton className="group-has-data-[sidebar=menu-action]/menu-item:pr-16" isActive={location.pathname === `/chat/${thread.id}`} render={<NavLink to={`/chat/${thread.id}`} />} tooltip={thread.title ?? 'Untitled chat'}>
                        <MessagesSquare aria-hidden />
                        <span className="min-w-0 truncate">{thread.title ?? 'Untitled chat'}</span>
                        <div data-sidebar="menu-action" className="absolute right-1 top-1 flex items-center gap-0.5 group-data-[collapsible=icon]:hidden">
                          <Button type="button" variant="ghost" size="icon-xs" className="cursor-pointer hover:bg-primary/15 hover:text-primary focus-visible:bg-primary/15 focus-visible:text-primary dark:hover:bg-primary/20" aria-label={`Edit ${thread.title ?? 'Untitled chat'}`} onClick={() => { setActionError(null); setDraftTitle(thread.title ?? ''); setEditingId(thread.id) }}>
                            <Pencil aria-hidden />
                          </Button>
                          <Button type="button" variant="ghost" size="icon-xs" className="cursor-pointer hover:bg-destructive/15 hover:text-destructive focus-visible:bg-destructive/15 focus-visible:text-destructive dark:hover:bg-destructive/20" aria-label={`Delete ${thread.title ?? 'Untitled chat'}`} disabled={deletingId === thread.id} onClick={() => void removeThread(thread.id, thread.title ?? 'Untitled chat')}>
                            <Trash2 aria-hidden />
                          </Button>
                        </div>
                      </SidebarMenuButton>
                    </>
                  )}
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
            {hasMore && !loading && listError == null && (
              <Button variant="ghost" size="sm" className="mt-2 w-full justify-start text-muted-foreground group-data-[collapsible=icon]:hidden" onClick={loadMore} disabled={loadingMore}>
                {loadingMore ? 'Loading older conversations…' : 'Load older conversations'}
              </Button>
            )}
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter className="border-t border-sidebar-border p-3">
        <UserMenu email={email} />
      </SidebarFooter>
    </Sidebar>
  )
}
