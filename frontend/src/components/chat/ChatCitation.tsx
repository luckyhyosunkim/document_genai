import { useRef, useState } from 'react'
import { ExternalLink } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { MarkdownContent } from '@/components/chat/MarkdownContent'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { chatApi } from '@/lib/chat-api'
import type { Citation, CitationTable } from '@/lib/chat-message'

const filingDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: 'UTC' })

export function ChatCitation({ citation }: { citation: Citation }) {
  const [open, setOpen] = useState(false)
  const [table, setTable] = useState<CitationTable | null>(citation.table ?? null)
  const [tableLoading, setTableLoading] = useState(false)
  const [tableError, setTableError] = useState(false)
  const requested = useRef(Boolean(citation.table))
  const location = [
    citation.section,
    citation.pages.length > 0 ? `Page${citation.pages.length > 1 ? 's' : ''} ${citation.pages.join(', ')}` : null,
  ].filter(Boolean).join(' · ')
  const source = URL.canParse(citation.sourceUrl) ? new URL(citation.sourceUrl) : null

  function openSource(open: boolean) {
    setOpen(open)
    if (!open || requested.current || !citation.quote.includes('|')) return
    requested.current = true
    setTableLoading(true)
    void chatApi.citationTable(citation.documentId, citation.chunkId, citation.quote).then(
      (result) => setTable(result.table),
      () => setTableError(true),
    ).finally(() => setTableLoading(false))
  }

  return (
    <Sheet open={open} onOpenChange={openSource}>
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
          {table ? (
            <div className="overflow-x-auto rounded-lg border bg-card">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Filing table excerpt</caption>
                <thead>
                  <tr className="border-b bg-muted/50 text-xs font-semibold text-muted-foreground">
                    {table.headers.map((header, index) => <th key={index} scope="col" className="px-3 py-3">{header}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {table.rows.map((row, rowIndex) => (
                    <tr key={rowIndex} className={rowIndex === table.citedRow ? 'border-b bg-accent/60 font-medium' : 'border-b last:border-0'}>
                      {row.map((cell, cellIndex) => <td key={cellIndex} className="px-3 py-3 align-top">{cell}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <blockquote className="rounded-lg border bg-muted/40 p-4 text-sm leading-relaxed [overflow-wrap:anywhere]">
              {tableLoading && <p role="status" className="mb-2 text-xs text-muted-foreground">Loading filing table…</p>}
              {tableError && <p className="mb-2 text-xs text-muted-foreground">Table headings could not be loaded. Showing the cited excerpt.</p>}
              <MarkdownContent text={citation.quote} />
            </blockquote>
          )}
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
