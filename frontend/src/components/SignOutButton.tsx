import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { supabase } from '@/lib/supabase'

export function SignOutButton() {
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
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <Button variant="outline" onClick={signOut} disabled={pending}>
        {pending ? 'Signing out…' : 'Sign out'}
      </Button>
    </>
  )
}
