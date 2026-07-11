SCORING_MODELS = [
    {
        "key": "PERCENTAGE",
        "label": "Model A — EPT Pass/Fail + Linear Percent",
        "formula_display": "Score% = 100 − ((100 − P) / T) × EPT",
        "pass_condition": "Pass if EPT ≤ T",
        "params": ["T (Max EPT)", "P (Min Pass Score%)"],
    },
    # {
    #     "key": "EPT",
    #     "label": "Model B — Pure EPT",
    #     "formula_display": "EPT only; no percent",
    #     "pass_condition": "Pass if EPT ≤ T",
    #     "params": ["T (Max EPT)"],
    # },
]

NORMALIZATION_TYPES = [
    {
        "key": "per_1000_words",
        "label": "per 1,000 words",
        "formula_display": "N = (Words/1000) × total_errors",
    },
    {
        "key": "per_100_segments",
        "label": "per 100 segments",
        "formula_display": "N = (Segments/100) × total_errors",
    },
    {
        "key": "none",
        "label": "none",
        "formula_display": "N = 1",
    },
]
