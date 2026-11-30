const findingLabels = {
  confirmed_match: 'Confirmed match on the BMF list',
  possible_match: 'Possible match on the BMF list · Review required',
  no_match: 'No match found on the BMF list',
  listed: 'Listed on the HFU list',
  not_listed: 'Not listed on the HFU list',
}

export function sourceFindingLabel(finding) {
  return findingLabels[finding] ?? 'Source result unavailable'
}
