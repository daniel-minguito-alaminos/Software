import { t } from './i18n'

const findingKeys = {
  confirmed_match: 'bmfConfirmed',
  possible_match: 'bmfPossible',
  no_match: 'bmfNoMatch',
  listed: 'hfuListed',
  not_listed: 'hfuNotListed',
  active: 'gisaActive',
  inactive: 'gisaInactive',
  unknown: 'gisaUnknown',
  no_record: 'gisaNoRecord',
  ambiguous_match: 'gisaAmbiguous',
}

const firmenbuchKeys = {
  found: 'firmenbuchFound',
  no_record: 'firmenbuchNoRecord',
  ambiguous_match: 'firmenbuchAmbiguous',
}

export function sourceFindingLabel(finding, sourceName) {
  const keys = sourceName === 'Firmenbuch' ? firmenbuchKeys : findingKeys
  return t(keys[finding] ?? 'sourceResultUnavailable')
}

export function sourceNameLabel(name) {
  if (name === 'BMF Fake Company List') return t('bmfSource')
  if (name === 'HFU List') return t('hfuSource')
  return name
}

export function sourceDescription(source, { saved = false } = {}) {
  if (source.error?.code === 'firmenbuch_demo') return t('firmenbuchDemo')

  if (source.status === 'checked') {
    if (source.finding && source.name !== 'VIES') return sourceFindingLabel(source.finding, source.name)
    if (saved) return t(source.valid ? 'validVatHistory' : 'invalidVatHistory')
    return t(source.valid ? 'validVAT' : 'invalidVATResult')
  }

  if (source.status === 'unavailable') {
    return t(source.error?.code === 'timeout' ? 'lookupTimedOut' : 'sourceUnavailable')
  }

  if (source.status === 'missing_input') {
    const requiresFirmenbuch = source.name === 'GISA' || source.name === 'Firmenbuch'
    return t(requiresFirmenbuch ? 'missingFirmenbuch' : 'missingVAT')
  }

  return t('notImplemented')
}
