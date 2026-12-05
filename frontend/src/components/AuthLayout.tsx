import { Outlet } from 'react-router-dom'

export function AuthLayout() {
  return (
    <main className="grid min-h-svh place-items-center bg-muted/50 px-4 py-10">
      <section className="w-full max-w-sm rounded-xl border bg-card p-6 text-card-foreground shadow-sm sm:p-8">
        <p className="mb-6 text-sm font-medium text-muted-foreground">Document GenAI</p>
        <Outlet />
      </section>
    </main>
  )
}
