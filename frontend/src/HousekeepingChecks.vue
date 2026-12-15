<script setup>
import { computed, onMounted, ref } from 'vue'
import { request } from './api/auth'
import { formatDate, t } from './i18n'

const emit = defineEmits(['deleted'])
const checks = ref([])
const selected = ref([])
const confirmation = ref(null)
const loading = ref(true)
const deleting = ref(false)
const error = ref('')
const deletedCount = ref(0)
const maxSelection = 100

function keyOf(check) {
  return `${check.kind}:${check.id}`
}

function recordLabel(check) {
  return t('storedCheckLabel', {
    identifier: check.identifier || t('unknownIdentifier'),
    kind: t(check.kind === 'manual' ? 'manualCheck' : 'combinedCheck'),
    id: check.id,
    date: formatDate(check.checked_at),
  })
}

const selectedChecks = computed(() =>
  checks.value.filter((check) => selected.value.includes(keyOf(check))),
)

async function loadChecks() {
  loading.value = true
  selected.value = []
  error.value = ''
  try {
    checks.value = await request('/housekeeping/checks')
  } catch (err) {
    checks.value = []
    error.value = err.messageKey ?? 'genericError'
  } finally {
    loading.value = false
  }
}

async function deleteChecks() {
  if (deleting.value || !confirmation.value?.length) return

  deleting.value = true
  error.value = ''
  deletedCount.value = 0
  const records = confirmation.value

  try {
    await request('/housekeeping/checks/delete', {
      method: 'POST',
      body: JSON.stringify({
        manual_ids: records.filter((check) => check.kind === 'manual').map((check) => check.id),
        combined_ids: records.filter((check) => check.kind === 'combined').map((check) => check.id),
      }),
    })
    deletedCount.value = records.length
    confirmation.value = null
    emit('deleted')
    await loadChecks()
  } catch (err) {
    if (err.status === 404) {
      confirmation.value = null
      await loadChecks()
      emit('deleted')
    }
    error.value = err.messageKey ?? 'genericError'
  } finally {
    deleting.value = false
  }
}

onMounted(loadChecks)
</script>

<template>
  <section class="housekeeping" aria-labelledby="housekeeping-title">
    <h2 id="housekeeping-title">{{ t('manageSavedChecks') }}</h2>
    <p v-if="deletedCount" role="status">{{ t('checksDeleted', { count: deletedCount }) }}</p>
    <p v-if="error" role="alert">{{ t(error) }}</p>
    <p v-if="loading" role="status">{{ t('loadingChecks') }}</p>
    <p v-else-if="!checks.length && !error">{{ t('noSavedChecks') }}</p>
    <fieldset v-else-if="checks.length" :disabled="deleting || !!confirmation">
      <legend>{{ t('selectSavedChecks') }}</legend>
      <label v-for="check in checks" :key="keyOf(check)">
        <input
          v-model="selected"
          type="checkbox"
          :value="keyOf(check)"
          :disabled="selected.length >= maxSelection && !selected.includes(keyOf(check))"
        />
        {{ recordLabel(check) }}
      </label>
    </fieldset>
    <button
      v-if="checks.length && !confirmation"
      class="button outline"
      type="button"
      :disabled="loading || deleting || !selectedChecks.length"
      @click="confirmation = selectedChecks"
    >
      {{ t('deleteSelectedChecks') }}
    </button>
    <section v-if="confirmation" class="confirmation" aria-labelledby="confirm-title">
      <h3 id="confirm-title">{{ t('confirmPermanentDeletion') }}</h3>
      <p>{{ t('checksDeletionPermanent') }}</p>
      <ul>
        <li v-for="check in confirmation" :key="keyOf(check)">{{ recordLabel(check) }}</li>
      </ul>
      <div class="actions">
        <button class="button" type="button" :disabled="deleting" @click="deleteChecks">
          {{ t(deleting ? 'deletingChecks' : 'confirmDeletion') }}
        </button>
        <button class="button outline" type="button" :disabled="deleting" @click="confirmation = null">
          {{ t('cancel') }}
        </button>
      </div>
    </section>
  </section>
</template>

<style scoped>
.housekeeping { margin-top: 28px; padding: 24px; background: white; border: 1px solid #c6d9ee; border-radius: 12px; }
fieldset { border: 1px solid #c6d9ee; border-radius: 7px; margin-bottom: 16px; max-height: 360px; overflow: auto; }
label { display: flex; align-items: flex-start; gap: 10px; padding: 8px; overflow-wrap: anywhere; }
.confirmation { margin-top: 16px; padding: 16px; border: 1px solid #ad3939; border-radius: 7px; overflow-wrap: anywhere; }
</style>
