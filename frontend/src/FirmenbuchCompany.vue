<script setup>
defineProps({
  company: { type: Object, required: true },
})
</script>

<template>
  <div class="company">
    <strong>{{ company.company_name }} · FN {{ company.firmenbuch_number }}</strong>
    <p v-if="company.legal_form">Legal form · {{ company.legal_form }}</p>
    <p v-if="company.registered_office">Registered office · {{ company.registered_office }}</p>
    <p v-if="company.address">Address · {{ company.address }}</p>
    <p v-if="company.business_activity">Registered activity · {{ company.business_activity }}</p>

    <template v-if="company.representatives?.length">
      <p>Representatives in the extract</p>
      <ul>
        <li
          v-for="person in company.representatives"
          :key="JSON.stringify([person.person_id, person.role_code, person.role, person.representation])"
        >
          {{ person.name }}<span v-if="person.role || person.role_code">
            · {{ person.role || person.role_code }}
          </span>
          <p v-if="person.representation">{{ person.representation }}</p>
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
