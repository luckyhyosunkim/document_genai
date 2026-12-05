function required(name: string, value: unknown): string {
  if (typeof value !== 'string' || !value.trim()) {
    throw new Error(`${name} is required`)
  }

  return value.trim()
}

function httpUrl(name: string, value: unknown): string {
  const url = URL.parse(required(name, value))
  if (
    !url || !['http:', 'https:'].includes(url.protocol) ||
    url.username || url.password || url.search || url.hash
  ) {
    throw new Error(`${name} must be an HTTP or HTTPS base URL`)
  }

  return url.href.replace(/\/+$/, '')
}

export const env = {
  apiBaseUrl: httpUrl('VITE_API_BASE_URL', import.meta.env.VITE_API_BASE_URL),
  supabaseUrl: httpUrl('VITE_SUPABASE_URL', import.meta.env.VITE_SUPABASE_URL),
  supabaseAnonKey: required('VITE_SUPABASE_ANON_KEY', import.meta.env.VITE_SUPABASE_ANON_KEY),
}
