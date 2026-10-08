import re


BIS_KEYWORDS = [
    "bis",
    "bureau of indian standards",
    "indian standard",
    "indian standards",
    "is ",
    "scheme-i",
    "scheme-ii",
    "isi",
    "crs",
    "qco",
    "quality control order",
    "hallmark",
    "huid",
    "certification",
    "standard",
    "standards",
    "ప్రమాణం",
    "ప్రమాణాలు",
    "ధృవీకరణ",
    "హాల్‌మార్కింగ్",
    "హాల్మార్కింగ్",
    "मानक",
    "मानकों",
    "प्रमाणन",
    "हॉलमार्किंग",
]


def is_bis_related(query: str) -> bool:
    """
    Lightweight first-pass scope checker.

    Returns True when the query contains terminology
    strongly associated with BIS / Indian Standards.
    """

    if not query:
        return False

    query_lower = query.lower().strip()

    for keyword in BIS_KEYWORDS:

        if keyword == "is ":
            # Match "IS 1786", "IS 456", etc.
            if re.search(r"\bis\s+\d", query_lower):
                return True

        elif keyword in query_lower:
            return True

    # Check for question patterns related to standards, quality, testing or regulations
    standard_inquiry_patterns = [
        r"\b(?:what|which|any|list|find|show|is there|are there)\b.*?\b(?:standard|specification|norm|code|test|requirement|rule|order|guideline)",
        r"\b(?:how to|where can i|who can)\b.*?\b(?:certify|test|license|register|comply|apply)",
        r"\b(?:mandatory|compulsory|licensed|approved|regulated|prohibited)\b",
        r"\b(?:testing|certification|laboratory|lab|isi mark|hallmark|qco|scheme)\b",
    ]
    for pattern in standard_inquiry_patterns:
        if re.search(pattern, query_lower):
            return True

    # Product/domain terms that commonly map to BIS standards.
    product_terms = [
        "water",
        "bottled water",
        "packaged water",
        "drinking water",
        "mineral water",
        "mobile",
        "mobile phone",
        "smartphone",
        "smart phone",
        "cell phone",
        "telephone",
        "handset",
        "pressure cooker",
        "cooker",
        "power bank",
        "gold jewellery",
        "gold jewelry",
        "gold",
        "silver",
        "jewellery",
        "jewelry",
        "helmet",
        "helmets",
        "packaged drinking water",
        "tmt",
        "steel bar",
        "steel bars",
        "toy",
        "toys",
        "led",
        "lamp",
        "bulb",
        "cable",
        "cables",
        "wire",
        "wires",
        "conductor",
        "plug",
        "socket",
        "switch",
        "smart meter",
        "meter",
        "tyre",
        "tyres",
        "tires",
        "tire",
        "safety glass",
        "glass",
        "hdpe pipe",
        "pvc pipe",
        "pipe",
        "pipes",
        "plywood",
        "wood",
        "timber",
        "geyser",
        "water heater",
        "heater",
        "safety shoes",
        "shoes",
        "footwear",
        "boots",
        "fire extinguisher",
        "solar pv",
        "solar panel",
        "solar",
        "pos machine",
        "cookware",
        "electric motor",
        "motor",
        "ceiling fan",
        "fan",
        "kitchen chimney",
        "range hood",
        "chimney",
        "ev charging",
        "evse",
        "biometric",
        "aadhaar",
        "roofing sheet",
        "structural steel",
        "cement",
        "concrete",
        "steel",
        "iron",
        "steel tube",
        "cement testing",
        "steel testing",
        "testing laboratory",
        "testing laboratories",
        "test laboratory",
        "test laboratories",
        "transformer",
        "battery",
        "batteries",
        "refrigerator",
        "air conditioner",
        "ac",
        "microwave",
        "television",
        "tv",
        "computer",
        "laptop",
        "tablet",
        "medical device",
        "syringe",
        "mask",
        "gloves",
        "fertilizer",
        "pesticide",
        "paint",
        "varnish",
        "leather",
        "textile",
        "cotton",
        "silk",
        "food",
        "milk",
        "oil",
        "edible oil",
        "gas cylinder",
        "lpg",
        "gas stove",
        "stove",
        "fire safety",
        "alarm",
        "elevator",
        "lift",
        "road",
        "building",
        "bridge",
        "ప్రెజర్ కుక్కర్",
        "స్టీల్",
        "బంగారం",
        "హెల్మెట్",
        "నీరు",
        "బొమ్మలు",
        "మొబైల్",
        "ఫోన్",
        "సిమెంట్",
        "కేబుల్",
        "ప్రమాణం",
        "प्रेशर कुकर",
        "स्टील",
        "सोना",
        "हेलमेट",
        "पानी",
        "खिलौने",
        "मोबाइल",
        "फोन",
        "सीमेंट",
        "केबल",
        "मानक",
    ]

    for term in product_terms:
        # Match as whole word or phrase
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, query_lower):
            return True

    return False


def get_scope_response(language="en"):
    responses = {
        "te": (
            "నేను BIS ప్రమాణాలు, భారతీయ ప్రమాణాలు, BIS ధృవీకరణ మరియు "
            "సంబంధిత Quality Control Orders గురించి మాత్రమే సహాయం చేయగలను. "
            "ఈ పరిధిలోని ప్రశ్నలను అడగండి."
        ),
        "hi": (
            "मैं BIS मानकों, भारतीय मानकों, BIS प्रमाणन और संबंधित Quality "
            "Control Orders के बारे में ही सहायता कर सकता हूँ। कृपया इसी "
            "दायरे में प्रश्न पूछें।"
        ),
    }

    return {
        "answer": responses.get(language, (
            "I'm StandIQ, an assistant focused on BIS standards, "
            "Indian Standards, BIS certification, and related "
            "Quality Control Orders. I can only answer questions "
            "within that scope."
        )),
        "sources": []
    }