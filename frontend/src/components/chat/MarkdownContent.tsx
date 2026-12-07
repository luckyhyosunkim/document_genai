import type { ReactNode } from 'react'

import { ChatCitation } from '@/components/chat/ChatCitation'
import type { Citation } from '@/lib/chat-message'

function cellsFrom(line: string) {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  return trimmed.split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, '|'))
}

function isTableRow(line: string) {
  return line.includes('|') && cellsFrom(line).length > 1
}

function isSeparatorRow(cells: string[]) {
  return cells.every((cell) => /^:?-{3,}:?$/.test(cell))
}

function inlineContent(text: string, citationMap: Map<number, Citation>): ReactNode[] {
  return text.split(/(\[\d+\])/).map((part, index) => {
    const citation = index % 2 === 1 ? citationMap.get(Number(part.slice(1, -1))) : undefined
    return citation ? <ChatCitation key={index} citation={citation} /> : part
  })
}

export function MarkdownContent({ text, citations = [] }: { text: string; citations?: Citation[] }) {
  const citationMap = new Map(citations.map((citation) => [citation.number, citation]))
  const lines = text.split(/\r?\n/)
  const blocks: ReactNode[] = []

  for (let index = 0; index < lines.length;) {
    if (!lines[index].trim()) {
      index += 1
      continue
    }

    if (isTableRow(lines[index])) {
      const rows: string[][] = []
      while (index < lines.length && isTableRow(lines[index])) {
        rows.push(cellsFrom(lines[index]))
        index += 1
      }

      const hasHeader = rows.length > 1 && isSeparatorRow(rows[1])
      const header = hasHeader ? rows[0] : []
      const body = hasHeader ? rows.filter((_, rowIndex) => rowIndex > 1) : rows
      blocks.push(
        <div key={`table-${index}`} className="my-3 max-w-full overflow-x-auto rounded-lg border border-border">
          <table aria-label={header.length > 0 ? undefined : 'Table excerpt'} className="w-full min-w-max border-collapse text-left text-xs">
            {header.length > 0 && (
              <thead className="bg-muted/70 font-medium text-foreground">
                <tr>{header.map((cell, cellIndex) => <th key={cellIndex} scope="col" className="border-b border-border px-3 py-2">{inlineContent(cell, citationMap)}</th>)}</tr>
              </thead>
            )}
            <tbody>
              {body.map((row, rowIndex) => (
                <tr key={rowIndex} className="odd:bg-background even:bg-muted/30">
                  {row.map((cell, cellIndex) => <td key={cellIndex} className="border-b border-border px-3 py-2 last:border-b-0">{inlineContent(cell, citationMap)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    const paragraph: string[] = []
    while (index < lines.length && lines[index].trim() && !isTableRow(lines[index])) {
      paragraph.push(lines[index])
      index += 1
    }
    blocks.push(<p key={`paragraph-${index}`} className="my-1 whitespace-pre-wrap">{inlineContent(paragraph.join('\n'), citationMap)}</p>)
  }

  return <div className="text-sm leading-7 [overflow-wrap:anywhere]">{blocks}</div>
}
