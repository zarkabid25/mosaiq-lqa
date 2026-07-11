from django.db import models


class LocaleChoices(models.TextChoices):
    """Locale choices for vendors"""

    # English
    EN_US = "en_US", "English (US)"
    EN_GB = "en_GB", "English (UK)"
    EN_AU = "en_AU", "English (Australia)"
    EN_CA = "en_CA", "English (Canada)"

    # Spanish
    ES_ES = "es_ES", "Spanish (Spain)"
    ES_MX = "es_MX", "Spanish (Mexico)"
    ES_AR = "es_AR", "Spanish (Argentina)"

    # French
    FR_FR = "fr_FR", "French (France)"
    FR_CA = "fr_CA", "French (Canada)"
    FR_BE = "fr_BE", "French (Belgium)"

    # German
    DE_DE = "de_DE", "German (Germany)"
    DE_AT = "de_AT", "German (Austria)"
    DE_CH = "de_CH", "German (Switzerland)"

    # Other European
    IT_IT = "it_IT", "Italian"
    PT_PT = "pt_PT", "Portuguese (Portugal)"
    PT_BR = "pt_BR", "Portuguese (Brazil)"
    NL_NL = "nl_NL", "Dutch"

    # Asian
    ZH_CN = "zh_CN", "Chinese (Simplified)"
    ZH_TW = "zh_TW", "Chinese (Traditional)"
    JA_JP = "ja_JP", "Japanese"
    KO_KR = "ko_KR", "Korean"

    # Other
    AR_SA = "ar_SA", "Arabic"
    RU_RU = "ru_RU", "Russian"
    HI_IN = "hi_IN", "Hindi"
