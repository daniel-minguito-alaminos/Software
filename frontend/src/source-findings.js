const findingLabels = {
  confirmed_match: 'Confirmed match on the BMF list',
  possible_match: 'Possible match on the BMF list · Review required',
  no_match: 'No match found on the BMF list',
  listed: 'Listed on the HFU list',
  not_listed: 'Not listed on the HFU list',
  active: 'Active GISA licences found',
  inactive: 'Inactive GISA licence found',
  unknown: 'GISA licence status unknown',
  no_record: 'No GISA licences found',
  ambiguous_match: 'GISA could not confirm the licence holder',
}

const firmenbuchLabels = {
  found: 'Company registration found',
  no_record: 'No Firmenbuch record found',
  ambiguous_match: 'Firmenbuch could not confirm the company · Review required',
}

export function sourceFindingLabel(finding, sourceName) {
  const labels = sourceName === 'Firmenbuch' ? firmenbuchLabels : findingLabels
  return labels[finding] ?? 'Source result unavailable'
}
