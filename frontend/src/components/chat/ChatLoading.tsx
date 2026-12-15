export function ChatLoading({ label }: { label: string }) {
  return (
    <div role="status" aria-atomic="true" className="w-full max-w-64 space-y-3 rounded-xl border bg-card px-5 py-4 text-center shadow-sm">
      <p className="text-sm font-medium text-card-foreground">{label}</p>
      <div aria-hidden className="h-1.5 overflow-hidden rounded-full bg-primary/15">
        <div className="mx-auto h-full w-1/3 rounded-full bg-primary motion-safe:animate-loading-bar" />
      </div>
    </div>
  )
}
