export async function modelApi(path, method = 'GET', body) {
  const response = await fetch('/api/v1' + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    cache: 'no-store',
  })
  if (response.status === 204) return
  const data = await response.json()
  if (!response.ok) {
    const detail = data.detail
    throw new Error(typeof detail === 'string' ? detail :
      Array.isArray(detail) ? detail.map(error => error.msg).join('；') : '操作失败')
  }
  return data
}
