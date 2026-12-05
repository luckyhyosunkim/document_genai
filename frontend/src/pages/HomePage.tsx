import { useState } from 'react'
import type { User } from '@supabase/supabase-js'

import { Button } from '@/components/ui/button'
import { supabase } from '@/lib/supabase'

export function HomePage({ user }: { user: User }) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  async function signOut() {
    setPending(true)
    setError('')
    try {
      const { error } = await supabase.auth.signOut({ scope: 'local' })
      if (error) setError(error.message)
    } catch {
      setError('Sign-out failed. Try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">You’re signed in</h1>
      <p className="mt-2 break-all text-sm text-muted-foreground">{user.email}</p>
      {error && <p role="alert" className="mt-4 text-sm text-destructive">{error}</p>}
      <Button className="mt-6" variant="outline" onClick={signOut} disabled={pending}>
        {pending ? 'Signing out…' : 'Sign out'}
      </Button>
    </>
  )
}
