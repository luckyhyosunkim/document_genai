import { useState } from 'react'

import { Button } from '@/components/ui/button'
import type { CitationTable } from '@/lib/chat-message'

type Props = { table: CitationTable; columns?: number[] }

export function FilingTable({ table, columns = [] }: Props) {
  const [expanded, setExpanded] = useState(false)
  const cited = table.citedRow
  const canExpand = cited !== null && table.rows.length > 5
  const start = canExpand && !expanded ? Math.max(0, Math.min(cited - 2, table.rows.length - 5)) : 0
  const rows = canExpand && !expanded ? table.rows.slice(start, start + 5) : table.rows
  const units = new Set(table.units?.flat().filter(Boolean))
  const commonUnit = units.size === 1 ? [...units][0] : null
  const group = cited !== null ? table.groups?.[cited] : null

  return (
    <section className="min-w-0 space-y-3">
      {table.title && <h3 className="text-sm font-semibold">{table.title}</h3>}
      {(group || commonUnit) && (
        <p className="text-xs text-muted-foreground">{[group, commonUnit].filter(Boolean).join(' · ')}</p>
      )}
      <div className="overflow-x-auto rounded-lg border bg-card">
        <table className="w-full border-separate border-spacing-0 text-right text-sm tabular-nums">
          <caption className="sr-only">{table.title || 'Filing table excerpt'}</caption>
          <thead>
            <tr className="bg-muted text-xs text-muted-foreground">
              {table.headers.map((header, index) => (
                <th key={index} scope="col" className="min-w-24 border-b px-3 py-3 align-bottom first:sticky first:left-0 first:bg-muted first:text-left">
                  {header.split(' · ').map((part, level) => <span className="block" key={level}>{part}</span>)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, ...values], offset) => {
              const index = start + offset
              const active = index === cited
              const parent = table.groups?.[index]
              return (
                <tr key={index} aria-current={active ? 'true' : undefined} className={active ? 'bg-accent font-semibold' : 'bg-card'}>
                  <th scope="row" className="sticky left-0 min-w-32 max-w-52 border-b bg-inherit px-3 py-3 text-left font-inherit [overflow-wrap:anywhere]">
                    {parent && parent !== group && <span className="block text-xs text-muted-foreground">{parent}</span>}
                    {label}
                  </th>
                  {values.map((value, col) => {
                    const unit = table.units?.[index]?.[col]
                    const status = table.statuses?.[index]?.[col]
                    const selected = active && columns.includes(col)
                    return (
                      <td key={col} className="border-b px-3 py-3 align-middle">
                        <span className={selected ? 'font-bold text-primary underline decoration-2 underline-offset-4' : undefined}>{value}</span>
                        {value && unit && !commonUnit && unit !== '%' && <span className="mt-1 block text-xs text-muted-foreground">{unit}</span>}
                        {status && ['ambiguous', 'unresolved', 'conflict'].includes(status) && <span className="block text-xs text-muted-foreground">Check original</span>}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {canExpand && (
        <Button type="button" variant="outline" size="sm" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? 'Show cited rows' : `Show all ${table.rows.length} rows`}
        </Button>
      )}
      {table.notes?.map((note, i) => <p key={i} className="text-xs leading-relaxed text-muted-foreground">{note}</p>)}
    </section>
  )
}
