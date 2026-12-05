import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/api'
import { chatErrorMessage } from '@/lib/chat-errors'
import { supabase } from '@/lib/supabase'

export function ChatFailure({ error, fallback, retry, retryLabel = 'Try again' }: {
  error: unknown
  fallback: string
  retry?: () => void
  retryLabel?: string
}) {
  const needsSignIn = error instanceof ApiError && error.status === 401
  const [pending, setPending] = useState(false)
  const [signOutFailed, setSignOutFailed] = useState(false)

  async function signInAgain() {
    setPending(true)
    setSignOutFailed(false)
    try {
      const { error } = await supabase.auth.signOut({ scope: 'local' })
      if (error) setSignOutFailed(true)
    } catch {
      setSignOutFailed(true)
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-destructive/20 bg-card p-3">
      <p className="text-sm text-destructive" role="alert">
        {signOutFailed ? 'Could not reset your session. Try again.' : chatErrorMessage(error, fallback)}
      </p>
      {needsSignIn ? (
        <Button variant="outline" disabled={pending} onClick={signInAgain}>Sign in again</Button>
      ) : retry && (
        <Button variant="outline" onClick={retry}>{retryLabel}</Button>
      )}
    </div>
  )
}
