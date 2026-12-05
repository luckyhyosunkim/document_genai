import { useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { supabase } from '@/lib/supabase'

const inputClass = 'h-11 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-2 focus-visible:outline-ring'

export function AuthPage({ mode }: { mode: 'sign-in' | 'sign-up' }) {
  const { state } = useLocation()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [confirmationRequired, setConfirmationRequired] = useState(false)
  const signingUp = mode === 'sign-up'
  const action = signingUp ? 'Create account' : 'Sign in'
  const alternatePath = signingUp ? '/sign-in' : '/sign-up'

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const credentials = {
      email: String(form.get('email')).trim(),
      password: String(form.get('password')),
    }
    setPending(true)
    setError('')

    try {
      const result = signingUp
        ? await supabase.auth.signUp({
            ...credentials,
            options: { emailRedirectTo: new URL('/', window.location.origin).href },
          })
        : await supabase.auth.signInWithPassword(credentials)

      if (result.error) setError(result.error.message)
      else if (signingUp && !result.data.session) setConfirmationRequired(true)
    } catch {
      setError('We could not reach Supabase. Try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">{confirmationRequired ? 'Check your email' : action}</h1>
      {confirmationRequired ? (
        <p className="mt-3 text-sm leading-6 text-muted-foreground" role="status">
          If your email is eligible for signup, you’ll receive a link to confirm it. Follow the link to open the app.
        </p>
      ) : (
        <form className="mt-6 space-y-4" onSubmit={handleSubmit} aria-busy={pending}>
          <div className="space-y-1.5">
            <label htmlFor="email" className="block text-sm font-medium">Email</label>
            <input id="email" name="email" type="email" autoComplete="email" required className={inputClass} />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="password" className="block text-sm font-medium">Password</label>
            <input id="password" name="password" type="password" autoComplete={signingUp ? 'new-password' : 'current-password'} required className={inputClass} />
          </div>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <Button type="submit" className="h-11 w-full" disabled={pending}>
            {pending ? (signingUp ? 'Creating account…' : 'Signing in…') : action}
          </Button>
        </form>
      )}
      <p className="mt-6 text-sm text-muted-foreground">
        {signingUp ? 'Already have an account?' : 'New to Document GenAI?'}{' '}
        <Link className="font-medium text-foreground underline underline-offset-4" to={alternatePath} state={state}>
          {signingUp ? 'Sign in' : 'Create an account'}
        </Link>
      </p>
    </>
  )
}
