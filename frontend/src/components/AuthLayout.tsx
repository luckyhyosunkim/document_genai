import { Outlet } from 'react-router-dom'
import { FileSearch } from 'lucide-react'

export function AuthLayout() {
  return (
    <main className="grid min-h-svh bg-background lg:grid-cols-[minmax(0,1fr)_minmax(24rem,0.8fr)]">
      <section className="relative hidden overflow-hidden bg-sidebar p-12 text-sidebar-foreground lg:flex lg:flex-col lg:justify-between xl:p-16">
        <div className="absolute -right-32 -bottom-48 size-[32rem] rounded-full border border-sidebar-border/70" />
        <div className="absolute -right-16 -bottom-32 size-[24rem] rounded-full border border-sidebar-border/70" />
        <div className="relative flex items-center gap-3 font-semibold">
          <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground"><FileSearch aria-hidden className="size-5" /></span>
          Document GenAI
        </div>
        <div className="relative max-w-xl space-y-5">
          <p className="text-sm font-medium tracking-wide text-primary">RESEARCH WORKSPACE</p>
          <h1 className="text-4xl font-semibold leading-tight tracking-tight xl:text-5xl">Ask better questions of company filings.</h1>
          <p className="max-w-lg text-base leading-7 text-muted-foreground">Explore SEC filings with answers grounded in source passages you can verify.</p>
        </div>
        <p className="relative text-xs text-muted-foreground">Private workspace for company research</p>
      </section>
      <section className="grid min-h-svh place-items-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-sm rounded-2xl border bg-card p-6 text-card-foreground shadow-sm sm:p-8">
          <p className="mb-6 text-sm font-semibold lg:hidden">Document GenAI</p>
          <Outlet />
        </div>
      </section>
    </main>
  )
}
