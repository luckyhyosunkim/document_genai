import type { UIMessage } from 'ai'

export type CitationTable = {
  headers: string[]
  rows: string[][]
  citedRow: number | null
  title?: string | null
  groups?: string[]
  notes?: string[]
  units?: string[][]
  statuses?: string[][]
}

export type Citation = {
  number: number
  chunkId: string
  documentId: string
  accessionNumber: string
  ticker: string
  form: string
  filingDate: string
  reportDate: string | null
  fiscalYear: number
  sourceUrl: string
  section: string | null
  pages: number[]
  quote: string
  table?: CitationTable | null
  revisionId?: string | null
  tableId?: string | null
  rowId?: number | null
  columns?: number[]
}

export const turnStages = {
  reading: 'Reading conversation…',
  preparing: 'Preparing the answer…',
  searching: 'Searching SEC filings…',
  reviewing: 'Reviewing passages…',
  checking: 'Checking citations…',
  saving: 'Saving the reply…',
}

export const turnErrors = {
  retrieval_failed: 'Could not search the SEC filings. Try again.',
  grounding_failed: 'Could not verify the answer against the filings. Try again or narrow the question.',
  generation_failed: 'Could not prepare a reply. Try again.',
  save_unconfirmed: 'Could not confirm this turn. Check history before trying again.',
}

export type TurnStage = keyof typeof turnStages
export type TurnError = keyof typeof turnErrors

export type ChatMessage = UIMessage<unknown, {
  citation: Citation
  'turn-status': { stage: TurnStage }
  'turn-error': { code: TurnError }
}>
