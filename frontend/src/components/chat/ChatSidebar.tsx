import { FileText, Plus, MessagesSquare } from 'lucide-react'
import { NavLink, useLocation } from 'react-router-dom'

import { ChatFailure } from '@/components/chat/ChatFailure'
import { UserMenu } from '@/components/UserMenu'
import { Button } from '@/components/ui/button'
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

export function ChatSidebar({ threads, loading, hasMore, loadingMore, listError, createError, creating, email, refresh, create, loadMore }: {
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
}) {
  const location = useLocation()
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
            {!loading && listError == null && threads.length === 0 && (
              <p className="px-2 py-2 text-xs text-muted-foreground group-data-[collapsible=icon]:hidden">Your research conversations will appear here.</p>
            )}
            <SidebarMenu aria-label="Past conversations">
              {threads.map((thread) => (
                <SidebarMenuItem key={thread.id}>
                  <SidebarMenuButton isActive={location.pathname === `/chat/${thread.id}`} render={<NavLink to={`/chat/${thread.id}`} />} tooltip={thread.title ?? 'Untitled chat'}>
                    <MessagesSquare aria-hidden />
                    <span>{thread.title ?? 'Untitled chat'}</span>
                  </SidebarMenuButton>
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
