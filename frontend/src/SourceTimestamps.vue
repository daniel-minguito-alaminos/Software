<script>
const dateTimeFormat = new Intl.DateTimeFormat(undefined, {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZoneName: 'short',
})

// Returns a readable date/time with time zone, or null when the value is missing or invalid.
export function formatDateTime(value) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return dateTimeFormat.format(date)
}
</script>

<script setup>
import { computed } from 'vue'

// Sources that check against a downloaded (cached) dataset.
const REFERENCE_DATA_SOURCES = new Set(['BMF Fake Company List'])

const props = defineProps({
  source: { type: Object, required: true },
})

const checkedAt = computed(() => formatDateTime(props.source.checked_at))

// A failed lookup is never shown as "Checked at".
const checkLabel = computed(() => {
  if (props.source.status === 'checked' && checkedAt.value) return 'Checked at'
  if (props.source.status === 'unavailable' && checkedAt.value) return 'Lookup attempted at'
  return null
})

const showReferenceData = computed(
  () => REFERENCE_DATA_SOURCES.has(props.source.name) || props.source.reference_data_retrieved_at,
)
const referenceDataRetrievedAt = computed(() =>
  formatDateTime(props.source.reference_data_retrieved_at),
)
</script>

<template>
  <dd v-if="checkLabel">
    {{ checkLabel }} <time :datetime="source.checked_at">{{ checkedAt }}</time>
  </dd>
  <dd v-else>Checked at: Not available</dd>
  <template v-if="showReferenceData">
    <dd v-if="referenceDataRetrievedAt">
      Reference data retrieved at
      <time :datetime="source.reference_data_retrieved_at">{{ referenceDataRetrievedAt }}</time>
    </dd>
    <dd v-else>Reference data retrieved at: Not available</dd>
  </template>
</template>
