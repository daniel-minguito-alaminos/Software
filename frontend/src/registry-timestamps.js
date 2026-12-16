// Older checks can contain timezone-less UTC timestamps. Treat them as UTC,
// then display each instant in the Austrian time zone used by the registers.
export function formatRegistryTimestamp(value, locale) {
  if (typeof value !== 'string' || !value.includes('T')) return null

  const timestamp = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : `${value}Z`)
  if (!Number.isFinite(timestamp.getTime())) return null

  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: 'long',
    timeZone: 'Europe/Vienna',
  }).format(timestamp)
}

export function registryTimestamps(source) {
  const wasUnavailable = source.status === 'unavailable'
  const referenceTime = source.details?.dataset_imported_at ?? source.details?.dataset_retrieved_at

  return {
    lookupLabel: wasUnavailable ? 'lookupAttemptedAt' : 'lookupCheckedAt',
    lookupTime: source.status === 'checked' || wasUnavailable ? source.checked_at : null,
    showReference: source.source === 'BMF' || source.name === 'BMF Fake Company List' || !!referenceTime,
    referenceTime,
  }
}
