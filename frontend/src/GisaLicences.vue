<script setup>
import { t } from './i18n'

defineProps({
  licences: { type: Array, required: true },
})

const licenceStatusKeys = {
  active: 'licenceActive',
  inactive: 'licenceInactive',
  unknown: 'licenceUnknown',
}

function licenceStatus(status) {
  return t(licenceStatusKeys[status] || 'licenceUnknown')
}
</script>

<template>
  <ul class="licences">
    <li v-for="licence in licences" :key="licence.gisa_number">
      <strong>GISA {{ licence.gisa_number }}</strong>
      · {{ licenceStatus(licence.status) }}

      <div v-if="licence.company_name">
        {{ licence.company_name }}
      </div>

      <div v-if="licence.description">
        {{ licence.description }}
      </div>

      <div v-if="licence.responsible_person">
        {{ t('responsiblePerson') }} ·
        {{ licence.responsible_person.first_name }}
        {{ licence.responsible_person.last_name }}
      </div>

      <div v-if="licence.detail_error">
        {{ t('additionalDetailsUnavailable') }}
      </div>
    </li>
  </ul>
</template>

<style scoped>
.licences {
  padding-inline-start: 1.25rem;
}

.licences li + li {
  margin-block-start: 0.75rem;
}
</style>
