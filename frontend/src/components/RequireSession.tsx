import type { Session } from '@supabase/supabase-js'
import { Navigate, Outlet, useLocation } from 'react-router-dom'

export function RequireSession({ session }: { session: Session | null }) {
  const { pathname, search, hash } = useLocation()

  if (!session) {
    return <Navigate to="/sign-in" replace state={{ from: { pathname, search, hash } }} />
  }

  return <Outlet />
}
