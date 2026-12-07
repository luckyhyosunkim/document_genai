import { ExternalLink } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import type { Citation } from '@/lib/chat-message'

const filingDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: 'UTC' })

export function ChatCitation({ citation }: { citation: Citation }) {
  const location = [
    citation.section,
    citation.pages.length > 0 ? `Page${citation.pages.length > 1 ? 's' : ''} ${citation.pages.join(', ')}` : null,
  ].filter(Boolean).join(' · ')
  const source = URL.canParse(citation.sourceUrl) ? new URL(citation.sourceUrl) : null

  return (
    <Sheet>
      <SheetTrigger render={
        <Button
          type="button"
          variant="outline"
          size="xs"
          className="min-w-7 px-1 align-baseline font-semibold text-primary"
          aria-label={`Citation ${citation.number}, ${citation.ticker} fiscal ${citation.fiscalYear} ${citation.form}`}
        />
      }>
        [{citation.number}]
      </SheetTrigger>
      <SheetContent className="overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-lg">
        <SheetHeader className="pr-12">
          <SheetTitle>{citation.ticker} · Form {citation.form}</SheetTitle>
          <SheetDescription>
            Fiscal {citation.fiscalYear} · Filed <time dateTime={citation.filingDate}>{filingDate.format(new Date(citation.filingDate))}</time>
          </SheetDescription>
        </SheetHeader>
        <div className="space-y-5 px-5 pb-6">
          {location && <p className="text-sm font-medium text-muted-foreground">{location}</p>}
          <blockquote className="rounded-lg border bg-muted/40 p-4 text-sm leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere]">
            {citation.quote}
          </blockquote>
          {source?.protocol === 'https:' && (
            <a href={source.href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 text-sm font-medium text-primary underline underline-offset-4">
              Open original SEC filing <ExternalLink aria-hidden className="size-4" />
            </a>
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}
