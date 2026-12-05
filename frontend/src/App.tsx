import { useEffect, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { Navigate, Route, Routes, useLocation, type Path } from 'react-router-dom'

import { AuthLayout } from '@/components/AuthLayout'
import { RequireSession } from '@/components/RequireSession'
import { supabase } from '@/lib/supabase'
import { AuthPage } from '@/pages/AuthPage'
import { ChatIndexPage } from '@/pages/ChatIndexPage'
import { ChatLayout } from '@/pages/ChatLayout'
import { ChatThreadPage } from '@/pages/ChatThreadPage'

function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined)
  const { state } = useLocation()
  const returnPath: Partial<Path> | undefined = state?.from

  useEffect(() => {
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_, session) => {
      setSession(session)
    })
    return () => subscription.unsubscribe()
  }, [])

  if (session === undefined) {
    return <main className="grid min-h-svh place-items-center"><p role="status">Checking your session…</p></main>
  }

  return (
    <Routes>
      <Route element={<AuthLayout />}>
        <Route path="/sign-in" element={session ? <Navigate to={returnPath ?? '/chat'} replace /> : <AuthPage key="sign-in" mode="sign-in" />} />
        <Route path="/sign-up" element={session ? <Navigate to={returnPath ?? '/chat'} replace /> : <AuthPage key="sign-up" mode="sign-up" />} />
      </Route>
      <Route element={<RequireSession session={session} />}>
        <Route index element={<Navigate to="/chat" replace />} />
        <Route path="/chat" element={session && <ChatLayout key={session.user.id} email={session.user.email} />}>
          <Route index element={<ChatIndexPage />} />
          <Route path=":threadId" element={<ChatThreadPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
