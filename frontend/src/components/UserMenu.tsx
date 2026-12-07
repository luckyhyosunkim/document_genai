import { useState } from 'react'
import { LogOut, Monitor, Moon, Sun } from 'lucide-react'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { useTheme, type Theme } from '@/components/ThemeContext'
import { supabase } from '@/lib/supabase'

const themes = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
] as const

export function UserMenu({ email }: { email?: string }) {
  const { theme, setTheme } = useTheme()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const initials = email?.slice(0, 1).toUpperCase() ?? 'A'

  async function signOut() {
    setPending(true)
    setError('')
    try {
      const { error: signOutError } = await supabase.auth.signOut({ scope: 'local' })
      if (signOutError) setError(signOutError.message)
    } catch {
      setError('Sign-out failed. Try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="flex items-center gap-2">
      <Sheet>
        <SheetTrigger render={<Button variant="ghost" className="h-10 w-full justify-start gap-2 px-2 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0" aria-label="Account settings" />}>
          <Avatar size="sm"><AvatarFallback>{initials}</AvatarFallback></Avatar>
          <span className="min-w-0 flex-1 truncate text-left text-sm group-data-[collapsible=icon]:hidden">{email ?? 'Account'}</span>
        </SheetTrigger>
        <SheetContent className="data-[side=right]:w-full data-[side=right]:sm:max-w-sm">
          <SheetHeader>
            <SheetTitle>Account settings</SheetTitle>
            <SheetDescription>{email ?? 'Manage your workspace preferences.'}</SheetDescription>
          </SheetHeader>
          <div className="space-y-6 px-5 pb-6">
            <section className="space-y-3" aria-labelledby="appearance-heading">
              <h2 id="appearance-heading" className="text-sm font-medium">Appearance</h2>
              <div role="group" aria-label="Color theme" className="flex gap-2">
                {themes.map(({ value, label, icon: Icon }) => (
                  <Button key={value} type="button" variant={theme === value ? 'default' : 'outline'} aria-pressed={theme === value} className="flex-1" onClick={() => setTheme(value as Theme)}>
                    <Icon aria-hidden className="size-4" /> {label}
                  </Button>
                ))}
              </div>
            </section>
            <section className="space-y-3 border-t pt-5" aria-labelledby="session-heading">
              <h2 id="session-heading" className="text-sm font-medium">Session</h2>
              <Button type="button" variant="destructive" className="w-full justify-start" onClick={signOut} disabled={pending}>
                <LogOut aria-hidden className="size-4" /> {pending ? 'Signing out…' : 'Sign out'}
              </Button>
              {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            </section>
          </div>
        </SheetContent>
      </Sheet>
    </div>
  )
}
