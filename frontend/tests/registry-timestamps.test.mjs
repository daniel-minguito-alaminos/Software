import assert from 'node:assert/strict'
import test from 'node:test'
import { formatRegistryTimestamp, registryTimestamps } from '../src/registry-timestamps.js'

test('displays the recorded live lookup in the Austrian time zone', () => {
  const source = { source: 'VIES', status: 'checked', checked_at: '2026-12-16T00:45:00Z' }
  const { lookupLabel, lookupTime, showReference } = registryTimestamps(source)

  assert.equal(lookupLabel, 'lookupCheckedAt')
  assert.equal(showReference, false)
  assert.match(formatRegistryTimestamp(lookupTime, 'en-GB'), /01:45:00\s+(?:CET|GMT\+1)/)
  assert.match(formatRegistryTimestamp('2026-07-15T00:00:00Z', 'en-GB'), /02:00:00\s+(?:CEST|GMT\+2)/)
  assert.equal(formatRegistryTimestamp('2026-12-16T00:45:00', 'en-GB'), formatRegistryTimestamp(lookupTime, 'en-GB'))
})

test('preserves separate recorded times for a cached dataset, including older results', () => {
  const source = {
    source: 'BMF', status: 'checked', checked_at: '2026-12-16T00:45:00Z',
    details: { dataset_retrieved_at: '2026-12-14T23:00:00Z' },
  }
  const timing = registryTimestamps(source)

  assert.equal(timing.showReference, true)
  assert.equal(timing.referenceTime, source.details.dataset_retrieved_at)
  assert.notEqual(formatRegistryTimestamp(timing.lookupTime, 'en-GB'), formatRegistryTimestamp(timing.referenceTime, 'en-GB'))
  const importedAt = '2026-12-15T01:00:00Z'
  source.details.dataset_imported_at = importedAt
  assert.equal(registryTimestamps(source).referenceTime, importedAt)
  assert.equal(registryTimestamps(source).lookupTime, source.checked_at)
})

test('distinguishes unsuccessful attempts from skipped and missing timestamps', () => {
  const attemptedAt = '2026-12-16T00:45:00Z'
  const failed = registryTimestamps({ status: 'unavailable', checked_at: attemptedAt })
  assert.equal(failed.lookupLabel, 'lookupAttemptedAt')
  assert.equal(failed.lookupTime, attemptedAt)
  assert.equal(registryTimestamps({ status: 'missing_input', checked_at: attemptedAt }).lookupTime, null)
  assert.equal(formatRegistryTimestamp(registryTimestamps({ status: 'checked' }).lookupTime, 'en-GB'), null)
  assert.equal(formatRegistryTimestamp('invalid timestamp', 'en-GB'), null)
})
