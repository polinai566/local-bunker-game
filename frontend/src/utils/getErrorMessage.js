export async function getErrorMessage(response, fallback) {
  try {
    const data = await response.json()

    if (typeof data.detail === 'string') {
      return data.detail
    }

    if (Array.isArray(data.detail)) {
      return data.detail
        .map((item) => item.msg)
        .join('; ')
    }

    return fallback
  } catch {
    return fallback
  }
}
