export async function profiles(path = '', method = 'GET', body) {
  const response = await fetch('/api/v1/profiles' + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    cache: 'no-store',
  })
  if (response.status === 204) return
  if (response.status === 422) {
    throw new Error('请检查名称（最多 80 字，避免路径符号）及正文（最多 60000 字）。')
  }
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || '操作失败，请重试')
  return data
}
