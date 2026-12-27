"""Clinical facts the cleaning rules depend on: units, conversions, limits and drug names."""

UNIT_SPELLINGS = {
    "[iU]/L": "U/L",
    "K/uL": "10*3/uL",
    "ng/dl": "ng/dL",
    "mmHg": "mm[Hg]",
    "null": "",
    "{nominal}": "",
}

# LOINC code -> the single unit stored for that test. Tests not listed here keep
# the first unit seen in the file as their reference unit.
REFERENCE_UNIT = {
    "4548-4": "%",
    "2339-0": "mg/dL",
    "2345-7": "mg/dL",
    "38483-4": "mg/dL",
    "2160-0": "mg/dL",
    "2093-3": "mg/dL",
    "2085-9": "mg/dL",
    "18262-6": "mg/dL",
    "2571-8": "mg/dL",
    "2885-2": "g/dL",
    "10834-0": "g/dL",
    "1751-7": "g/dL",
    "718-7": "g/dL",
    "33914-3": "mL/min/{1.73_m2}",
    "29463-7": "kg",
    "8302-2": "cm",
    "8310-5": "Cel",
}

# (LOINC code or None for any test, from unit, to unit) -> (scale, offset)
CONVERSIONS = {
    ("4548-4", "mmol/mol", "%"): (0.09148, 2.152),
    ("2339-0", "mmol/L", "mg/dL"): (18.016, 0.0),
    ("2345-7", "mmol/L", "mg/dL"): (18.016, 0.0),
    ("38483-4", "umol/L", "mg/dL"): (1 / 88.42, 0.0),
    ("2160-0", "umol/L", "mg/dL"): (1 / 88.42, 0.0),
    ("2093-3", "mmol/L", "mg/dL"): (38.67, 0.0),
    ("2085-9", "mmol/L", "mg/dL"): (38.67, 0.0),
    ("18262-6", "mmol/L", "mg/dL"): (38.67, 0.0),
    ("2571-8", "mmol/L", "mg/dL"): (88.57, 0.0),
    (None, "g/L", "g/dL"): (0.1, 0.0),
    (None, "[lb_av]", "kg"): (0.45359237, 0.0),
    (None, "[in_i]", "cm"): (2.54, 0.0),
    (None, "[degF]", "Cel"): (5 / 9, -160 / 9),
}

# Labels that contradict the number beside them: (code, written unit) -> (low, high, true unit).
# Total protein is about 6-8 g/dL, so 68 "g/dL" can only be g/L. Globulin is about
# 2-3.5 g/dL, so 2.7 "g/L" can only be g/dL. Code 33914-3 is defined per 1.73 m2.
MISLABELLED = {
    ("2885-2", "g/dL"): (20.0, 120.0, "g/L"),
    ("10834-0", "g/L"): (0.5, 10.0, "g/dL"),
    ("33914-3", "mL/min"): (0.0, 250.0, "mL/min/{1.73_m2}"),
}

# Values outside these limits cannot come from a living patient in the reference unit.
POSSIBLE_RANGE = {
    "4548-4": (2.0, 20.0),
    "2339-0": (5.0, 2000.0),
    "2345-7": (5.0, 2000.0),
    "38483-4": (0.0, 75.0),
    "2160-0": (0.0, 75.0),
    "2885-2": (1.0, 15.0),
    "8480-6": (20.0, 350.0),
    "8462-4": (10.0, 250.0),
    "8867-4": (10.0, 350.0),
    "8310-5": (20.0, 46.0),
    "8302-2": (20.0, 280.0),
    "29463-7": (0.2, 650.0),
}

# Everyday names for codes whose official wording is hard to read.
PLAIN_NAMES = {
    "44054006": "Type 2 diabetes",
    "4548-4": "HbA1c",
    "33914-3": "Estimated GFR",
    "2085-9": "HDL cholesterol",
    "18262-6": "LDL cholesterol",
    "1742-6": "ALT",
    "1920-8": "AST",
}

BRAND_TO_GENERIC = {
    "camila": ("norethindrone",),
    "errin": ("norethindrone",),
    "jolivette": ("norethindrone",),
    "estrostep fe": ("ethinyl estradiol", "norethindrone"),
    "kyleena": ("levonorgestrel",),
    "liletta": ("levonorgestrel",),
    "mirena": ("levonorgestrel",),
    "levora": ("ethinyl estradiol", "levonorgestrel"),
    "seasonique": ("ethinyl estradiol", "levonorgestrel"),
    "natazia": ("dienogest", "estradiol valerate"),
    "norinyl": ("mestranol", "norethindrone"),
    "nuvaring": ("ethinyl estradiol", "etonogestrel"),
    "ortho tri-cyclen": ("ethinyl estradiol", "norgestimate"),
    "trinessa": ("ethinyl estradiol", "norgestimate"),
    "yaz": ("drospirenone", "ethinyl estradiol"),
    "verzenio": ("abemaciclib",),
    "pulmozyme": ("dornase alfa",),
    "vitamin b 12": ("cyanocobalamin",),
}

INGREDIENT_SPELLINGS = {
    "heparin sodium porcine": "heparin",
    "insulin human isophane": "insulin isophane",
    "regular insulin human": "insulin regular",
}

SALTS = {
    "hydrochloride", "hydrocholoride", "hydrobromide", "sulfate", "sodium", "potassium",
    "acetate", "maleate", "bitartrate", "propionate", "monohydrate", "succinate", "bromide",
}

# Here the "salt" word is part of the drug itself, not a formulation detail.
KEEP_WHOLE = {"ferrous sulfate", "sodium chloride", "calcium carbonate"}
