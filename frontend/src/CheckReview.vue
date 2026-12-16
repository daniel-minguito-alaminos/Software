<script setup>
import { computed, onMounted, ref } from 'vue'
import { request } from './api/auth'
import { language, t } from './i18n'
import { formatRegistryTimestamp } from './registry-timestamps'

const props = defineProps({ checkId: { type: Number, required: true } })

const internalReference = ref('')
const note = ref('')
const updatedAt = ref(null)
const loading = ref(true)
const ready = ref(false)
const saving = ref(false)
const saved = ref(false)
const error = ref('')
const reviewUrl = computed(() => `/partner-checks/${props.checkId}/review`)
const savedAt = computed(() =>
  formatRegistryTimestamp(updatedAt.value, language.value === 'de-DE' ? 'de-DE' : 'en-GB'),
)

function applyReview(review) {
  internalReference.value = review.internal_reference ?? ''
  note.value = review.note ?? ''
  updatedAt.value = review.updated_at
}

async function loadReview() {
  loading.value = true
  error.value = ''
  try {
    applyReview(await request(reviewUrl.value))
    ready.value = true
  } catch (err) {
    error.value = err.messageKey ?? 'genericError'
  } finally {
    loading.value = false
  }
}

async function saveReview() {
  if (!ready.value || saving.value) return
  saving.value = true
  error.value = ''
  saved.value = false
  try {
    const review = await request(reviewUrl.value, {
      method: 'PUT',
      body: JSON.stringify({ internal_reference: internalReference.value, note: note.value }),
    })
    applyReview(review)
    saved.value = true
  } catch (err) {
    error.value = err.messageKey ?? 'genericError'
  } finally {
    saving.value = false
  }
}

onMounted(loadReview)
</script>

<template>
  <section class="check-review" aria-labelledby="check-review-title">
    <h2 id="check-review-title">{{ t('checkReviewHeading') }}</h2>

    <p v-if="loading" role="status">{{ t('loading') }}</p>
    <p v-if="error" role="alert">{{ t(error) }}</p>
    <button v-if="!loading && !ready" class="button outline" type="button" @click="loadReview">
      {{ t('reloadCheckReview') }}
    </button>

    <form v-if="ready" @submit.prevent="saveReview" @input="saved = false">
      <fieldset :disabled="saving">
        <label for="check-internal-reference">{{ t('checkInternalReference') }}</label>
        <input id="check-internal-reference" v-model="internalReference" type="text" maxlength="120" />

        <label for="check-review-note">{{ t('checkReviewNote') }}</label>
        <textarea id="check-review-note" v-model="note" rows="4" maxlength="2000"></textarea>

        <button class="button" type="submit">
          {{ t(saving ? 'saving' : 'saveCheckReview') }}
        </button>
      </fieldset>
    </form>

    <p v-if="saved" role="status">{{ t('checkReviewSaved') }}</p>
    <p v-if="savedAt">{{ t('checkReviewUpdatedAt', { date: savedAt }) }}</p>
  </section>
</template>

<style scoped>
.check-review {
  max-width: 700px;
  margin: 24px 0;
  padding: 18px;
  border: 1px solid #c6d9ee;
  border-radius: 10px;
  background: #fff;
}

fieldset {
  display: grid;
  gap: 8px;
  border: 0;
  padding: 0;
  margin: 0;
  min-inline-size: 0;
}

input, textarea {
  width: 100%;
  font: inherit;
  padding: 8px 10px;
  border: 1px solid #a5bcd8;
  border-radius: 7px;
}

textarea { resize: vertical; }
fieldset .button { justify-self: start; margin-top: 4px; }
</style>
