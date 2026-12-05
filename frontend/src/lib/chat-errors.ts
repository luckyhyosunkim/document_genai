import { ApiError } from '@/lib/api'

export function chatErrorMessage(error: unknown, fallback: string) {
  if (!(error instanceof ApiError)) return fallback
  switch (error.status) {
    case 401: return 'Your session has ended. Sign in again.'
    case 403: return 'You don’t have access to this conversation.'
    case 404: return 'This conversation could not be found.'
    case 409: return 'This message ID is already associated with a saved turn. Check the conversation history.'
    case 422: return 'The chat request was invalid. Check the message and try again.'
    default: return error.isNetworkError ? 'The chat API could not be reached. Try again.' : fallback
  }
}
