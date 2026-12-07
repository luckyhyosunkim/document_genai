import { DefaultChatTransport } from 'ai'

import { ApiError } from '@/lib/api'
import type { ChatMessage } from '@/lib/chat-message'
import { env } from '@/lib/env'
import { supabase } from '@/lib/supabase'

export function createChatTransport() {
  return new DefaultChatTransport<ChatMessage>({
    api: `${env.apiBaseUrl}/chat/stream`,
    async prepareSendMessagesRequest({ id, messages, headers }) {
      const { data: { session }, error } = await supabase.auth.getSession()
      if (error || !session) {
        throw new ApiError('Your session has ended. Sign in again.', { status: 401, cause: error })
      }

      const requestHeaders = new Headers(headers)
      requestHeaders.set('Authorization', `Bearer ${session.access_token}`)
      return { headers: requestHeaders, body: { threadId: id, messages: messages.slice(-1) } }
    },
    async fetch(input, init) {
      let response: Response
      try {
        response = await fetch(input, init)
      } catch (cause) {
        if (init?.signal?.aborted) throw cause
        throw new ApiError('Could not reach the chat API.', { isNetworkError: true, cause })
      }
      if (response.ok) return response

      const payload: unknown = await response.json().catch(() => null)
      const detail = typeof payload === 'object' && payload !== null && 'detail' in payload
        ? payload.detail
        : undefined
      throw new ApiError(typeof detail === 'string' ? detail : 'The chat request failed.', {
        status: response.status,
        detail,
      })
    },
  })
}
