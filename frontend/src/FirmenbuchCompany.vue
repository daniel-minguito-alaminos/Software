
<script setup>
import { t } from './i18n'

defineProps({
  company: { type: Object, required: true },
})
</script>

<template>
  <div class="company">
    <strong>
      {{ company.company_name }} · FN {{ company.firmenbuch_number }}
    </strong>

    <p v-if="company.legal_form">
      {{ t('legalForm') }} · {{ company.legal_form }}
    </p>

    <p v-if="company.registered_office">
      {{ t('registeredOffice') }} · {{ company.registered_office }}
    </p>

    <p v-if="company.address">
      {{ t('address') }} · {{ company.address }}
    </p>

    <p v-if="company.business_activity">
      {{ t('registeredActivity') }} · {{ company.business_activity }}
    </p>

    <template v-if="company.representatives?.length">
      <p>{{ t('representatives') }}</p>

      <ul>
        <li
          v-for="person in company.representatives"
          :key="JSON.stringify([person.person_id, person.role_code, person.role, person.representation])"
        >
          {{ person.name }}
          <span v-if="person.role || person.role_code">
            · {{ person.role || person.role_code }}
          </span>

          <p v-if="person.representation">
            {{ person.representation }}
          </p>
        </li>
      </ul>
    </template>
  </div>
</template>


<style scoped>
.company {
  margin-block: 8px;
}

p {
  margin: 4px 0;
}

ul {
  margin: 4px 0;
  padding-inline-start: 1.25rem;
}
</style>
