// Enums use PascalCase with descriptive suffixes
export enum LocaleCodeEnum {
  // Existing locales
  NL_NL = 'nl_NL',
  SV_SE = 'sv_SE',
  CS_CZ = 'cs_CZ',
  UK_UA = 'uk_UA',
  HE_IL = 'he_IL',
  MS_MY = 'ms_MY',
  RO_RO = 'ro_RO',
  EL_GR = 'el_GR',
  
  // New locales
  EN_US = 'en_US',
  EN_GB = 'en_GB',
  FR_FR = 'fr_FR',
  DE_DE = 'de_DE',
  ES_ES = 'es_ES',
  ES_MX = 'es_MX',
  PT_BR = 'pt_BR',
  PT_PT = 'pt_PT',
  IT_IT = 'it_IT',
  RU_RU = 'ru_RU',
  ZH_CN = 'zh_CN',
  ZH_TW = 'zh_TW',
  JA_JP = 'ja_JP',
  KO_KR = 'ko_KR',
  AR_SA = 'ar_SA',
  HI_IN = 'hi_IN',
  BN_BD = 'bn_BD',
  TR_TR = 'tr_TR',
  VI_VN = 'vi_VN',
  TH_TH = 'th_TH',
  ID_ID = 'id_ID',
  FA_IR = 'fa_IR',
  PL_PL = 'pl_PL',
}

// Interfaces use PascalCase with descriptive suffixes
export interface LocaleOptionInterface {
  value: LocaleCodeEnum
  label: string
  flag: string
}

export interface LocaleGroupInterface {
  label: string
  options: LocaleOptionInterface[]
}

export interface LocaleInfoInterface {
  code: string
  displayName: string
  flag: string
  isValid: boolean
  language: string
  country: string
}

// Types use PascalCase with descriptive suffixes
export type SupportedLanguageType = string
export type LocalesByLanguageType = Record<string, LocaleCodeEnum[]>

// Constants use SCREAMING_SNAKE_CASE
export const LOCALE_DISPLAY_NAMES: Record<LocaleCodeEnum, string> = {
  // Existing locales
  [LocaleCodeEnum.NL_NL]: 'Dutch (Netherlands)',
  [LocaleCodeEnum.SV_SE]: 'Swedish (Sweden)',
  [LocaleCodeEnum.CS_CZ]: 'Czech (Czech Republic)',
  [LocaleCodeEnum.UK_UA]: 'Ukrainian (Ukraine)',
  [LocaleCodeEnum.HE_IL]: 'Hebrew (Israel)',
  [LocaleCodeEnum.MS_MY]: 'Malay (Malaysia)',
  [LocaleCodeEnum.RO_RO]: 'Romanian (Romania)',
  [LocaleCodeEnum.EL_GR]: 'Greek (Greece)',
  
  // New locales
  [LocaleCodeEnum.EN_US]: 'English (United States)',
  [LocaleCodeEnum.EN_GB]: 'English (United Kingdom)',
  [LocaleCodeEnum.FR_FR]: 'French (France)',
  [LocaleCodeEnum.DE_DE]: 'German (Germany)',
  [LocaleCodeEnum.ES_ES]: 'Spanish (Spain)',
  [LocaleCodeEnum.ES_MX]: 'Spanish (Mexico)',
  [LocaleCodeEnum.PT_BR]: 'Portuguese (Brazil)',
  [LocaleCodeEnum.PT_PT]: 'Portuguese (Portugal)',
  [LocaleCodeEnum.IT_IT]: 'Italian (Italy)',
  [LocaleCodeEnum.RU_RU]: 'Russian (Russia)',
  [LocaleCodeEnum.ZH_CN]: 'Chinese (Simplified - China)',
  [LocaleCodeEnum.ZH_TW]: 'Chinese (Traditional - Taiwan)',
  [LocaleCodeEnum.JA_JP]: 'Japanese (Japan)',
  [LocaleCodeEnum.KO_KR]: 'Korean (South Korea)',
  [LocaleCodeEnum.AR_SA]: 'Arabic (Saudi Arabia)',
  [LocaleCodeEnum.HI_IN]: 'Hindi (India)',
  [LocaleCodeEnum.BN_BD]: 'Bengali (Bangladesh)',
  [LocaleCodeEnum.TR_TR]: 'Turkish (Turkey)',
  [LocaleCodeEnum.VI_VN]: 'Vietnamese (Vietnam)',
  [LocaleCodeEnum.TH_TH]: 'Thai (Thailand)',
  [LocaleCodeEnum.ID_ID]: 'Indonesian (Indonesia)',
  [LocaleCodeEnum.FA_IR]: 'Persian (Iran)',
  [LocaleCodeEnum.PL_PL]: 'Polish (Poland)',
}

// Functions use camelCase
export function getLocaleDisplayName(localeCode: string): string {
  return LOCALE_DISPLAY_NAMES[localeCode as LocaleCodeEnum] || localeCode
}

export function getLocaleFlag(localeCode: string): string {
  const FLAG_MAP: Record<string, string> = {
    // Existing locales
    [LocaleCodeEnum.NL_NL]: '🇳🇱',
    [LocaleCodeEnum.SV_SE]: '🇸🇪',
    [LocaleCodeEnum.CS_CZ]: '🇨🇿',
    [LocaleCodeEnum.UK_UA]: '🇺🇦',
    [LocaleCodeEnum.HE_IL]: '🇮🇱',
    [LocaleCodeEnum.MS_MY]: '🇲🇾',
    [LocaleCodeEnum.RO_RO]: '🇷🇴',
    [LocaleCodeEnum.EL_GR]: '🇬🇷',
    
    // New locales
    [LocaleCodeEnum.EN_US]: '🇺🇸',
    [LocaleCodeEnum.EN_GB]: '🇬🇧',
    [LocaleCodeEnum.FR_FR]: '🇫🇷',
    [LocaleCodeEnum.DE_DE]: '🇩🇪',
    [LocaleCodeEnum.ES_ES]: '🇪🇸',
    [LocaleCodeEnum.ES_MX]: '🇲🇽',
    [LocaleCodeEnum.PT_BR]: '🇧🇷',
    [LocaleCodeEnum.PT_PT]: '🇵🇹',
    [LocaleCodeEnum.IT_IT]: '🇮🇹',
    [LocaleCodeEnum.RU_RU]: '🇷🇺',
    [LocaleCodeEnum.ZH_CN]: '🇨🇳',
    [LocaleCodeEnum.ZH_TW]: '🇹🇼',
    [LocaleCodeEnum.JA_JP]: '🇯🇵',
    [LocaleCodeEnum.KO_KR]: '🇰🇷',
    [LocaleCodeEnum.AR_SA]: '🇸🇦',
    [LocaleCodeEnum.HI_IN]: '🇮🇳',
    [LocaleCodeEnum.BN_BD]: '🇧🇩',
    [LocaleCodeEnum.TR_TR]: '🇹🇷',
    [LocaleCodeEnum.VI_VN]: '🇻🇳',
    [LocaleCodeEnum.TH_TH]: '🇹🇭',
    [LocaleCodeEnum.ID_ID]: '🇮🇩',
    [LocaleCodeEnum.FA_IR]: '🇮🇷',
    [LocaleCodeEnum.PL_PL]: '🇵🇱',
  }
  return FLAG_MAP[localeCode] || '🌍'
}

// Helper function to get language code from locale
export function getLanguageFromLocale(locale: string): string {
  return locale.split('_')[0]
}

// Helper function to get country code from locale
export function getCountryFromLocale(locale: string): string {
  return locale.split('_')[1]
}

// Helper function to group locales by language
export function getLocalesByLanguage(): LocalesByLanguageType {
  const localesByLanguage: LocalesByLanguageType = {}
  
  Object.values(LocaleCodeEnum).forEach(locale => {
    const language = getLanguageFromLocale(locale)
    if (!localesByLanguage[language]) {
      localesByLanguage[language] = []
    }
    localesByLanguage[language].push(locale)
  })
  
  return localesByLanguage
}

// Helper function to get all supported languages
export function getSupportedLanguages(): SupportedLanguageType[] {
  return Array.from(new Set(Object.values(LocaleCodeEnum).map(locale => getLanguageFromLocale(locale))))
}

// Helper function to get all locales as options for select components
export function getLocaleSelectOptions(): LocaleOptionInterface[] {
  return Object.values(LocaleCodeEnum).map(locale => ({
    value: locale,
    label: LOCALE_DISPLAY_NAMES[locale],
    flag: getLocaleFlag(locale)
  }))
}

// Helper function to get locale option by code
export function getLocaleOption(localeCode: string): LocaleOptionInterface | null {
  const locale = localeCode as LocaleCodeEnum
  if (!Object.values(LocaleCodeEnum).includes(locale)) {
    return null
  }
  
  return {
    value: locale,
    label: LOCALE_DISPLAY_NAMES[locale],
    flag: getLocaleFlag(locale)
  }
}
