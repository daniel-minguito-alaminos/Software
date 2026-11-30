const findingLabels = {
  confirmed_match: 'Confirmed match on the BMF list',
  possible_match: 'Possible match on the BMF list · Review required',
  no_match: 'No match found on the BMF list',
}

export function bmfFindingLabel(finding) {
  return findingLabels[finding] ?? 'BMF result unavailable'
}
