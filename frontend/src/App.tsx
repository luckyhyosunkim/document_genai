import { useEffect, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { Navigate, Route, Routes, useLocation, type Path } from 'react-router-dom'

import { RequireSession } from '@/components/RequireSession'
import { supabase } from '@/lib/supabase'
import { AuthPage } from '@/pages/AuthPage'
import { HomePage } from '@/pages/HomePage'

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

  return (
    <main className="grid min-h-svh place-items-center bg-muted/50 px-4 py-10">
      <section className="w-full max-w-sm rounded-xl border bg-card p-6 text-card-foreground shadow-sm sm:p-8">
        <p className="mb-6 text-sm font-medium text-muted-foreground">Document GenAI</p>
        {session === undefined ? (
          <p role="status" className="text-sm">Checking your session…</p>
        ) : (
          <Routes>
            <Route path="/sign-in" element={session ? <Navigate to={returnPath ?? '/'} replace /> : <AuthPage key="sign-in" mode="sign-in" />} />
            <Route path="/sign-up" element={session ? <Navigate to={returnPath ?? '/'} replace /> : <AuthPage key="sign-up" mode="sign-up" />} />
            <Route element={<RequireSession session={session} />}>
              <Route index element={session && <HomePage user={session.user} />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        )}
      </section>
    </main>
  )
}

export default App
