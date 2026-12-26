"""Crop rotation advisor & botanical knowledge base for community gardens."""

ROTATION_GROUPS = [
    {
        "key": "legumes",
        "label": "Legumes (Nitrogen Fixers)",
        "family": "Fabaceae",
        "role": "Enriches soil nitrogen",
        "sun": ("full", "partial"),
        "days": (50, 80),
        "examples": ["Sitaw (Yardlong bean)", "Munggo", "Baguio beans", "Snap peas", "Cowpea"],
        "companions": ["Corn", "Cucumber", "Kangkong", "Eggplant"],
        "avoid": ["Onion", "Garlic", "Shallots"],
        "color": "#2d8a56",
        "next_key": "brassicas",
        "tip": "Cut stems at soil level after harvest so nitrogen-fixing root nodules stay in the bed.",
    },
    {
        "key": "brassicas",
        "label": "Leafy & Brassicas",
        "family": "Brassicaceae",
        "role": "Heavy nitrogen feeder",
        "sun": ("full", "partial"),
        "days": (28, 60),
        "examples": ["Pechay", "Mustasa", "Repolyo (Cabbage)", "Broccoli", "Kale", "Bok choy"],
        "companions": ["Onion", "Garlic", "Lettuce", "Celery", "Dill"],
        "avoid": ["Tomato", "Strawberry", "Pepper"],
        "color": "#1e7e6c",
        "next_key": "fruiting",
        "tip": "Follows legumes well to capitalize on freshly fixed nitrogen.",
    },
    {
        "key": "fruiting",
        "label": "Fruiting / Nightshades",
        "family": "Solanaceae",
        "role": "Heavy potassium & phosphorus feeder",
        "sun": ("full",),
        "days": (60, 100),
        "examples": ["Kamatis (Tomato)", "Talong (Eggplant)", "Sili (Chili/Pepper)", "Patatas"],
        "companions": ["Basil", "Marigold", "Garlic", "Carrot", "Pechay"],
        "avoid": ["Fennel", "Cabbage", "Corn"],
        "color": "#c2492a",
        "next_key": "roots",
        "tip": "Wait at least 2–3 seasons before replanting nightshades in the same plot to prevent wilt and blight.",
    },
    {
        "key": "cucurbits",
        "label": "Gourds & Vines",
        "family": "Cucurbitaceae",
        "role": "Heavy feeder (wide canopy)",
        "sun": ("full",),
        "days": (50, 90),
        "examples": ["Ampalaya", "Kalabasa (Squash)", "Upo", "Pipino (Cucumber)", "Patola"],
        "companions": ["Sitaw", "Corn", "Marigold", "Radish", "Onion"],
        "avoid": ["Potato", "Aromatic herbs (sage)"],
        "color": "#b87900",
        "next_key": "roots",
        "tip": "Trellis vining crops vertically to save bed space and reduce fungal mildew.",
    },
    {
        "key": "roots",
        "label": "Roots & Alliums",
        "family": "Alliaceae / Apiaceae",
        "role": "Light feeder & soil breaker",
        "sun": ("full", "partial"),
        "days": (45, 95),
        "examples": ["Sibuyas (Onion)", "Bawang (Garlic)", "Labanos (Radish)", "Carrots", "Spring onion"],
        "companions": ["Tomato", "Lettuce", "Cabbage", "Pepper"],
        "avoid": ["Sitaw", "Munggo", "Peas"],
        "color": "#6f4e9e",
        "next_key": "legumes",
        "tip": "Root and allium crops loosen soil and naturally deter aphids before starting the cycle again with legumes.",
    },
    {
        "key": "greens",
        "label": "Quick Greens & Herbs",
        "family": "Asteraceae / Convolvulaceae",
        "role": "Light feeder, fast turnaround",
        "sun": ("partial", "shade", "full"),
        "days": (21, 50),
        "examples": ["Kangkong", "Alugbati", "Lettuce", "Malunggay", "Basil", "Mint", "Coriander"],
        "companions": ["Carrots", "Radish", "Tomato", "Pechay"],
        "avoid": ["Fennel"],
        "color": "#3d8c40",
        "next_key": "legumes",
        "tip": "Ideal for partial or shady plots and quick intercropping between slow-maturing main crops.",
    },
]

GROUP_BY_KEY = {g["key"]: g for g in ROTATION_GROUPS}

_FAMILY_KEYWORDS = [
    ("legumes", ("fabaceae", "legume", "bean", "sitaw", "munggo", "mongo", "pea", "peanut", "mani", "cowpea", "bataw", "sigarilyas", "patani", "soy")),
    ("brassicas", ("brassicaceae", "brassica", "pechay", "petsay", "mustasa", "cabbage", "repolyo", "broccoli", "cauliflower", "kale", "bok", "radish", "labanos", "turnip", "mustard")),
    ("fruiting", ("solanaceae", "nightshade", "tomato", "kamatis", "eggplant", "talong", "pepper", "sili", "chili", "potato", "patatas", "capsicum", "okra")),
    ("cucurbits", ("cucurbitaceae", "cucurbit", "squash", "kalabasa", "pumpkin", "cucumber", "pipino", "ampalaya", "bitter", "upo", "patola", "sayote", "melon", "zucchini", "gourd")),
    ("roots", ("alliaceae", "amaryllidaceae", "apiaceae", "onion", "sibuyas", "garlic", "bawang", "shallot", "leek", "carrot", "celery", "kintsay", "beet", "ginger", "luya", "taro", "gabi", "camote", "kamote")),
    ("greens", ("asteraceae", "convolvulaceae", "basellaceae", "lamiaceae", "lettuce", "litsugas", "kangkong", "alugbati", "spinach", "basil", "mint", "herb", "coriander", "wansoy", "parsley", "saluyot", "talbos", "malunggay")),
]


def classify_crop(crop_name: str, crop_family: str = "") -> dict | None:
    """Best-effort mapping of a planted crop or family string to a rotation group."""
    text = f"{crop_family or ''} {crop_name or ''}".strip().lower()
    if not text:
        return None
    for key, terms in _FAMILY_KEYWORDS:
        if any(term in text for term in terms):
            return GROUP_BY_KEY[key]
    return None


def analyze_plot_rotation(recent_entries: list[dict], sun_exposure: str) -> dict:
    """Analyze a plot's recent planting history (list of {crop_name, crop_family, planted_on}).

    Privacy-safe: returns only group recommendations and warnings, never user details.
    """
    seen_groups = []
    for entry in recent_entries:
        grp = classify_crop(entry.get("crop_name", ""), entry.get("crop_family", ""))
        if grp:
            seen_groups.append(grp["key"])

    if not seen_groups:
        compatible = [g for g in ROTATION_GROUPS if sun_exposure in g["sun"]]
        return {
            "status": "fresh",
            "headline": "Fresh bed — ready to start a rotation",
            "summary": "No recent planting history recorded. Legumes or quick greens are great starter crops to build soil fertility.",
            "last_group": None,
            "recommended": compatible[:3],
            "avoid_keys": [],
            "recent_counts": {},
        }

    last_key = seen_groups[0]
    last_group = GROUP_BY_KEY[last_key]
    next_key = last_group["next_key"]
    counts = {}
    for k in seen_groups:
        counts[k] = counts.get(k, 0) + 1

    # Prefer the ideal next group plus compatible non-recently-used groups.
    recommended = []
    next_grp = GROUP_BY_KEY[next_key]
    if sun_exposure in next_grp["sun"]:
        recommended.append(next_grp)
    for g in ROTATION_GROUPS:
        if g["key"] == last_key or g in recommended:
            continue
        if sun_exposure in g["sun"] and counts.get(g["key"], 0) == 0:
            recommended.append(g)
    if len(recommended) < 2:
        for g in ROTATION_GROUPS:
            if g["key"] != last_key and g not in recommended and sun_exposure in g["sun"]:
                recommended.append(g)

    warning = None
    if len(seen_groups) >= 2 and seen_groups[0] == seen_groups[1]:
        warning = (
            f"Back-to-back {last_group['label']} detected. Rotating away reduces pest buildup "
            f"and restores depleted nutrients."
        )
    elif last_key in ("fruiting", "cucurbits", "brassicas"):
        warning = f"Avoid planting {last_group['family']} again in the next cycle."

    return {
        "status": "caution" if (len(seen_groups) >= 2 and seen_groups[0] == seen_groups[1]) else "rotate",
        "headline": f"Rotate away from {last_group['label']}",
        "summary": warning or last_group["tip"],
        "last_group": last_group,
        "recommended": recommended[:3],
        "avoid_keys": [last_key],
        "recent_counts": counts,
    }


def family_suggestions() -> list[str]:
    return [
        "Fabaceae (Legumes)",
        "Brassicaceae (Leafy & Brassicas)",
        "Solanaceae (Nightshades)",
        "Cucurbitaceae (Gourds & Vines)",
        "Alliaceae (Onions & Garlic)",
        "Apiaceae (Carrots & Herbs)",
        "Asteraceae (Lettuce)",
        "Convolvulaceae (Kangkong)",
        "Basellaceae (Alugbati)",
        "Lamiaceae (Basil & Mint)",
        "Malvaceae (Okra & Saluyot)",
    ]
