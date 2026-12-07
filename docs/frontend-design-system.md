# Frontend design system

The application uses shadcn components configured for Base UI (`base-nova`) and Tailwind CSS 4. Build new screens from the shared primitives and semantic theme colors rather than inventing isolated controls.

## Shared foundations

- `src/index.css` defines the light and dark semantic color tokens, including the conversation sidebar colors. Use utilities such as `bg-background`, `bg-card`, `text-muted-foreground`, `border-border`, and `ring-ring` so both themes stay consistent.
- `ThemeProvider` stores the user's `light`, `dark`, or `system` preference in local storage and applies the matching document theme.
- `components/ui/` contains shadcn primitives. Prefer `Button`, `Sheet`, `DropdownMenu`, `Sidebar`, `Avatar`, `Input`, and `Tooltip` for interaction patterns that recur across screens.
- `components/chat/` contains product-level patterns: conversation history, transcript, composer, failure messaging, and citation source details.

## Conversation workspace

- The shared `SidebarProvider` owns the collapsible desktop navigation and mobile sheet behavior. Keep new navigation inside `ChatSidebar` and preserve the active thread indicator and keyboard-accessible labels.
- `UserMenu` belongs in the sidebar footer. Account settings, theme selection, and sign-out should use the shared dropdown menu primitive.
- `ChatTranscript` owns the empty state and message layout. Add evidence actions through the citation component so citation numbers retain their exact source metadata and excerpt.
- `MarkdownContent` renders assistant prose and filing excerpts. It converts Markdown table syntax into safe, horizontally scrollable HTML tables using React elements rather than injecting raw HTML.
- `ChatComposer` owns draft entry, the live status region, and send/stop actions. Keep server status visible while work is active and allow stopping an in-flight turn.
- `ChatFailure` is the common recovery surface for loading and sending errors. Provide a retry only when repeating the relevant operation is safe.

## Interaction states

Interactive components should have visible keyboard focus, clear disabled and pending states, and a useful accessible name when the visual label is hidden at narrow widths. Use `role="status"` with polite live announcements for progress and `role="alert"` for errors that need immediate attention. Use `Sheet` for modal source or navigation panels so focus is contained and restored by the shared primitive.

Conversation history loads 25 threads at a time and offers an explicit action to load older entries. The backend derives a stable title from the first saved user question while preserving an explicitly supplied title.
