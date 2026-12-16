<script setup>
import { computed } from 'vue'
import FirmenbuchCompany from './FirmenbuchCompany.vue'
import GisaLicences from './GisaLicences.vue'
import { language, t } from './i18n'
import { formatRegistryTimestamp, registryTimestamps } from './registry-timestamps'
import { sourceDescription, sourceNameLabel } from './source-findings'

const props = defineProps({ check: { type: Object, required: true } })
const hfu = computed(() => props.check.sources.find((source) => source.hfu_details)?.hfu_details)
const rows = computed(() => props.check.sources.map((source) => ({
  source,
  timing: registryTimestamps(source),
})))

function displayTime(value) {
  const locale = language.value === 'de-DE' ? 'de-DE' : 'en-GB'
  return formatRegistryTimestamp(value, locale) ?? t('timestampUnavailable')
}

const overallLabels = {
  no_findings: 'noFindings',
  review_required: 'reviewRequired',
  inconclusive: 'inconclusive',
}
const sourceStatusLabels = {
  checked: 'sourceChecked',
  missing_input: 'sourceMissingInput',
  unavailable: 'unavailable',
  not_implemented: 'notImplemented',
}
const reviewFindings = new Set([
  'invalid', 'confirmed_match', 'possible_match', 'not_listed', 'no_record',
  'ambiguous_match', 'inactive', 'unknown',
])
const reviewErrors = new Set(['identity_mismatch', 'ambiguous_identity'])
const errorLabels = {
  provider_error: 'lookupProviderError',
  adapter_error: 'lookupAdapterError',
  adapter_not_configured: 'lookupNotConfigured',
  api_key_not_configured: 'lookupNotConfigured',
  caller_uid_not_configured: 'lookupNotConfigured',
  dataset_missing: 'bmfDatasetMissing',
  invalid_dataset: 'bmfDatasetInvalid',
  identity_mismatch: 'lookupIdentityMismatch',
  ambiguous_identity: 'lookupIdentityMismatch',
  unverified_identity: 'lookupIdentityMismatch',
}
const inputLabels = {
  vat_number: 'vatNumber',
  firmenbuch_number: 'firmenbuchNumber',
  gisa_number: 'gisaInputNumber',
  company_name: 'companyName',
}

function needsReview(source) {
  return reviewFindings.has(source.finding) || reviewErrors.has(source.error?.code)
    || (source.name === 'VIES' && source.status === 'checked' && source.valid === false)
}

function explanation(source) {
  const fields = source.details?.missing_fields ?? source.details?.any_of_fields
  if (source.status === 'missing_input' && fields?.length) {
    const formFields = Number.isInteger(props.check.id)
      ? fields.filter((field) => field === 'vat_number' || field === 'firmenbuch_number')
      : fields
    const displayed = formFields.length ? formFields : fields
    const label = source.details.any_of_fields && displayed.length > 1 ? 'sourceNeedsAnyInput' : 'sourceNeedsInput'
    return t(label, { fields: displayed.map((field) => t(inputLabels[field] ?? field)).join(', ') })
  }
  if (source.status === 'unavailable' && errorLabels[source.error?.code]) {
    return t(errorLabels[source.error.code])
  }
  return sourceDescription(source, { saved: true })
}
</script>

<template>
  <section class="check-results">
    <h2>{{ t('resultsFor', { identifier: check.identifier }) }}</h2>
    <p>{{ t('checkRecordedAt', { date: displayTime(check.checked_at) }) }}</p>

    <p v-if="check.overall_result" class="summary" :class="{ review: check.overall_result === 'review_required' }">
      <strong>{{ t('overallResult') }} · {{ t(overallLabels[check.overall_result]) }}</strong>
      <span> · {{ t(check.completion === 'complete' ? 'completeCheck' : 'incompleteCheck') }}</span>
    </p>

    <p v-if="hfu?.company_name">{{ t('companyNameHFU') }} · {{ hfu.company_name }}</p>
    <p v-if="hfu?.company_address">{{ t('companyAddressHFU') }} · {{ hfu.company_address }}</p>

    <dl>
      <div v-for="{ source, timing } in rows" :key="source.name" class="source">
        <dt>
          {{ sourceNameLabel(source.name) }}
          <span class="status" :class="source.status">{{ t(sourceStatusLabels[source.status]) }}</span>
          <span v-if="needsReview(source)" class="status review">{{ t('reviewRequired') }}</span>
          <span v-if="source.details?.dataset_stale" class="status review">{{ t('bmfDatasetStale') }}</span>
        </dt>
        <dd>{{ explanation(source) }}</dd>
        <dd>{{ t(timing.lookupLabel, { date: displayTime(timing.lookupTime) }) }}</dd>
        <dd v-if="timing.showReference">
          {{ t('referenceDataRetrievedAt', { date: displayTime(timing.referenceTime) }) }}
        </dd>
        <dd v-if="source.firmenbuch_details?.company">
          <FirmenbuchCompany :company="source.firmenbuch_details.company" />
        </dd>
        <dd v-if="source.gisa_licences?.length"><GisaLicences :licences="source.gisa_licences" /></dd>
        <template v-if="source.hfu_details">
          <dd>{{ t('hfuReferenceDate') }} · {{ source.hfu_details.reference_date }}</dd>
          <dd>{{ t('employerCategory') }} · {{ t(source.hfu_details.employer_listed ? 'listedStatus' : 'notListedStatus') }}</dd>
          <dd>{{ t('soleProprietorCategory') }} · {{ t(source.hfu_details.sole_proprietor_listed ? 'listedStatus' : 'notListedStatus') }}</dd>
        </template>
        <dd v-if="source.details">
          <details>
            <summary>{{ t('storedSourceEvidence') }}</summary>
            <pre>{{ JSON.stringify(source.details, null, 2) }}</pre>
          </details>
        </dd>
      </div>
    </dl>
  </section>
</template>

<style scoped>
.check-results { margin-top: 24px; }
.summary { padding: 12px; border-radius: 8px; background: #eaf4fd; }
.source { padding-block: 10px; border-top: 1px solid #c6d9ee; }
dt { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; font-weight: 700; }
dd { margin: 4px 0; }
.status { padding: 2px 8px; border: 1px solid #97a9bf; border-radius: 6px; font-size: .875rem; }
.checked { background: #e5f7ec; color: #174b30; }
.missing_input, .unavailable { background: #f0f3f6; color: #354456; }
.review { background: #fff1cf; color: #653c00; border-color: #ac7e29; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
