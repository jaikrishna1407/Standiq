import json
import os
import re
import math
import threading
import traceback
from collections import defaultdict

from app.firebase import db
from app.embedding_runtime import load_embedding_model
from app.structured_lookup import StructuredLookupIndex


os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

def _safe_str(s):
    try:
        return str(s).encode("ascii", "backslashreplace").decode("ascii")
    except Exception:
        return repr(s)


BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

DATA_DIR = os.path.join(BASE_DIR, "data")
PROCESSED_DIR = os.path.join(DATA_DIR, "processed")
NORMALIZED_DIR = os.path.join(DATA_DIR, "normalized")

LOCAL_EMBEDDINGS_PATH = os.path.join(
    PROCESSED_DIR,
    "local_knowledge_embeddings.jsonl"
)

EMBEDDING_CHUNKS_PATH = os.path.join(
    PROCESSED_DIR,
    "embedding_chunks.json"
)

STANDARDS_PATH = os.path.join(
    NORMALIZED_DIR,
    "standards",
    "bis_standards_master.json"
)

QCO_LINKS_PATH = os.path.join(
    NORMALIZED_DIR,
    "standards",
    "standard_qco_links.json"
)

LIMS_TESTS_DIR = os.path.join(
    NORMALIZED_DIR,
    "labs"
)

LIMS_TESTS_PATH = os.path.join(
    LIMS_TESTS_DIR,
    "bis_lims_tests.json"
)

LIMS_LABS_PATH = os.path.join(
    LIMS_TESTS_DIR,
    "bis_lims_labs.json"
)

STRUCTURED_LIMS_INDEX_PATH = os.path.join(
    PROCESSED_DIR,
    "structured_lims_lookup.sqlite3"
)

MODEL_NAME = (
    "sentence-transformers/"
    "paraphrase-multilingual-MiniLM-L12-v2"
)

MODEL_LOCAL_PATH = os.path.join(
    BASE_DIR,
    "models",
    "paraphrase-multilingual-MiniLM-L12-v2"
)

FIRESTORE_COLLECTION = "standard_chunks_local"
FIRESTORE_VECTOR_FIELD = "embedding"
FIRESTORE_VECTOR_DIMENSIONS = 384
QCO_OFFICIAL_URL = (
    "https://www.bis.gov.in/product-certification/"
    "products-under-compulsory-certification/?lang=en"
)


# ============================================================
# IS NUMBER EXTRACTION
# ============================================================

def extract_is_numbers(query):
    pattern = re.compile(
        r"\b(?:I\.S\.?|IS|IEC(?:\s*/\s*IS)?)\s*"
        r"(?:NO\.?\s*)?(\d{3,6})"
        r"(?:\s*\(??\s*(?:PART|PT)\s*[-./]?\s*(\d{1,3})\s*\)??)?"
        r"(?:\s*[:/-]?\s*(\d{4}))?",
        re.IGNORECASE,
    )

    identifiers = []
    for match in pattern.finditer(query or ""):
        number, part, year = match.groups()
        value = f"IS {number}"
        if part:
            value += f" Part {part}"
        if year:
            value += f":{year}"
        if value not in identifiers:
            identifiers.append(value)

    return identifiers


# ============================================================
# INTENT DETECTION
# ============================================================

def detect_intent(query):

    text = query.lower()
    is_numbers = extract_is_numbers(query)

    lab_terms = (
        "laborator",
        "laboratory",
        "lab ",
        "testing lab",
        "test lab",
        "test laborator",
        "where can i test",
        "where to test",
        "can test",
        "testing facility",
        "testing centre",
        "testing center",
    )

    qco_terms = (
        "qco",
        "quality control order",
        "quality control orders",
        "mandatory order",
        "regulatory order",
    )

    testing_terms = (
        "what tests",
        "which tests",
        "tests required",
        "required tests",
        "testing requirements",
        "test requirements",
        "what testing",
        "which testing",
        "tests for",
        "test for",
        "chemical requirement",
        "physical requirement",
        "testing requirement",
        "test method",
        "test methods",
        "clause requirement",
        "requirements under clause",
        "requirement under clause",
        "requirements of clause",
        "requirement of clause",
        "clause ",
        "chemical requirements",
        "physical requirements",
        "testing procedure",
        "testing procedures",
        "test procedure",
        "test procedures",
    )

    standard_terms = (
        "which standard",
        "what standard",
        "applicable standard",
        "applicable bis",
        "bis standard",
        "indian standard",
        "standard applies",
        "standard for",
        "which bis",
        "what bis",
    )

    if any(
        term in text
        for term in lab_terms
    ):
        return "laboratory"

    if any(
        term in text
        for term in qco_terms
    ):
        return "qco"

    if is_numbers and any(
        term in text
        for term in testing_terms
    ):
        return "testing"

    if any(
        term in text
        for term in standard_terms
    ):
        return "standard"

    if is_numbers:
        return "standard"

    return "general"


# ============================================================
# COSINE SIMILARITY
# ============================================================

def cosine_similarity(a, b):

    if not a or not b:
        return 0.0

    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0

    for x, y in zip(a, b):

        dot += x * y
        norm_a += x * x
        norm_b += y * y

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot / (
        math.sqrt(norm_a)
        * math.sqrt(norm_b)
    )


# ============================================================
# SEARCH TEXT NORMALIZATION
# ============================================================

def normalize_search_text(value):

    if value is None:
        return ""

    text = str(value).lower()

    text = re.sub(
        r"[^a-z0-9]+",
        " ",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    ).strip()

    return text


# ============================================================
# DOMAIN SYNONYMS & QUERY EXPANSION
# ============================================================

DOMAIN_SYNONYMS = {
    # Water & Beverages
    "bottled water": ["packaged drinking water", "packaged natural mineral water", "drinking water"],
    "packaged water": ["packaged drinking water", "packaged natural mineral water"],
    "mineral water": ["packaged natural mineral water", "packaged drinking water"],
    "drinking water": ["packaged drinking water", "drinking water specification"],
    "water": ["drinking water", "packaged drinking water", "water quality"],

    # Mobile Phones, Computers & Electronics
    "smart phone": ["cellular mobile phone", "mobile telephone", "mobile handset", "smartphone"],
    "smartphone": ["cellular mobile phone", "mobile telephone", "mobile handset", "smart phone"],
    "mobile phone": ["cellular mobile phone", "mobile telephone", "mobile handset", "smart phone"],
    "cell phone": ["cellular mobile phone", "mobile telephone", "mobile handset"],
    "mobile": ["cellular mobile phone", "mobile telephone", "mobile handset", "smartphone"],
    "phone": ["cellular mobile phone", "mobile telephone", "mobile handset"],
    "laptop": ["portable computer", "laptop computer", "notebook computer"],
    "computer": ["information technology equipment", "microcomputer", "laptop"],
    "tablet": ["tablet computer", "electronic tablet"],
    "power bank": ["power bank for portable applications", "secondary lithium battery"],
    "battery": ["lithium ion batteries", "secondary cells and batteries", "lead acid storage batteries"],
    "batteries": ["lithium ion batteries", "secondary cells and batteries"],
    "charger": ["power adapter", "battery charger", "power adaptor for electronic devices"],

    # Safety & Protective Gear
    "helmet": ["protective helmet", "protective helmets for motorcycle riders", "safety helmet", "industrial safety helmets"],
    "helmets": ["protective helmets for motorcycle riders", "protective helmet", "safety helmet"],
    "safety helmet": ["industrial safety helmets", "protective helmets for motorcycle riders"],
    "safety shoes": ["safety footwear", "leather safety boots and shoes", "protective footwear"],
    "shoes": ["safety footwear", "shoes", "boots"],
    "footwear": ["safety footwear", "leather shoes"],
    "fire extinguisher": ["portable fire extinguisher", "fire safety equipment"],

    # Construction & Building Materials
    "cement": ["portland cement", "ordinary portland cement", "pozzolana cement", "masonry cement", "cement concrete"],
    "concrete": ["plain and reinforced concrete", "ready mixed concrete", "cement concrete"],
    "steel": ["high strength deformed steel bars", "tmt steel bars", "structural steel", "carbon steel"],
    "steel bar": ["high strength deformed steel bars for concrete reinforcement", "tmt bars"],
    "steel bars": ["high strength deformed steel bars for concrete reinforcement", "tmt bars"],
    "tmt": ["high strength deformed steel bars for concrete reinforcement", "tmt bars"],
    "plywood": ["plywood for general purposes", "marine plywood", "shuttering plywood"],
    "tile": ["ceramic tiles", "vitrified tiles", "paving tiles"],
    "tiles": ["ceramic tiles", "vitrified tiles", "paving tiles"],
    "glass": ["safety glass for architectural and automotive", "toughened glass"],

    # Cables & Electricals
    "cable": ["pvc insulated electric cables", "crosslinked polyethylene insulated cables", "electric cables"],
    "cables": ["pvc insulated electric cables", "crosslinked polyethylene insulated cables", "electric cables"],
    "wire": ["pvc insulated winding wires", "copper wires", "electric cables and wires"],
    "wires": ["pvc insulated winding wires", "copper wires", "electric cables and wires"],
    "plug": ["plugs and socket outlets", "electric plugs"],
    "plugs": ["plugs and socket outlets"],
    "socket": ["plugs and socket outlets", "switch socket"],
    "sockets": ["plugs and socket outlets"],
    "switch": ["switches for domestic and similar purposes"],
    "switches": ["switches for domestic and similar purposes"],
    "transformer": ["power transformer", "distribution transformer"],
    "transformers": ["power transformer", "distribution transformer"],
    "led": ["self-ballasted led lamps for general lighting services", "led luminaires"],
    "bulb": ["self-ballasted led lamps", "tungsten filament lamps"],
    "lamps": ["self-ballasted led lamps", "fluorescent lamps"],

    # Household & Appliances
    "pressure cooker": ["domestic pressure cooker", "pressure cookers"],
    "cooker": ["domestic pressure cooker", "electric cooker"],
    "toy": ["safety of toys", "mechanical and physical properties of toys", "electric toys"],
    "toys": ["safety of toys", "mechanical and physical properties of toys", "electric toys"],
    "gas stove": ["domestic gas stoves for use with lpg", "gas stoves"],
    "stove": ["domestic gas stoves for use with lpg"],
    "fan": ["electric ceiling type fans and regulators", "ceiling fan"],
    "ceiling fan": ["electric ceiling type fans and regulators", "ceiling fan"],
    "geyser": ["stationary electric storage water heaters", "electric water heater"],
    "water heater": ["stationary electric storage water heaters", "electric storage water heater"],

    # Pipes & Infrastructure
    "pipe": ["polyethylene pipes for water supply", "unplasticized pvc pipes", "hdpe pipes"],
    "pipes": ["polyethylene pipes for water supply", "unplasticized pvc pipes", "hdpe pipes"],
    "hdpe pipe": ["polyethylene pipes for water supply", "hdpe pipes"],
    "pvc pipe": ["unplasticized pvc pipes for potable water supplies"],

    # Precious Metals & Jewellery
    "gold": ["hallmarking of gold jewellery", "gold alloys", "purity of gold"],
    "gold jewellery": ["hallmarking of gold jewellery", "purity of gold", "gold articles"],
    "gold jewelry": ["hallmarking of gold jewellery", "purity of gold", "gold articles"],
    "silver": ["hallmarking of silver jewellery", "purity of silver"],
}


def extract_product_concept(query: str) -> str:
    """Extract the core product or subject from natural language questions."""
    if not query:
        return ""
    q = query.lower().strip()
    q = re.sub(
        r"\b(?:what|which|any|give me|tell me|show me|find|is there|are there|how to|where can i|who can|is|are)\b",
        " ",
        q,
    )
    q = re.sub(
        r"\b(?:bis|indian standards?|standards?|specifications?|requirements?|qco|quality control orders?|isi mark|isi|crs|code|norm|norms|rule|rules|applies to|applicable to|applicable|for|under|in india)\b",
        " ",
        q,
    )
    q = re.sub(r"[^\w\s]", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    return q


def expand_query_terms(query: str) -> list[str]:
    """
    Lightweight, generalized query expansion.
    Returns related technical BIS terms and official synonyms while keeping original query.
    """
    if not query:
        return []

    q_lower = query.lower().strip()
    concept = extract_product_concept(query)

    expanded = []

    # Check direct phrases or concept in DOMAIN_SYNONYMS
    for term, synonyms in DOMAIN_SYNONYMS.items():
        if term == q_lower or term == concept:
            for s in synonyms:
                if s not in expanded:
                    expanded.append(s)
        elif re.search(r"\b" + re.escape(term) + r"\b", q_lower):
            for s in synonyms:
                if s not in expanded:
                    expanded.append(s)

    if not expanded and concept:
        words = concept.split()
        for w in words:
            if w in DOMAIN_SYNONYMS:
                for s in DOMAIN_SYNONYMS[w]:
                    if s not in expanded:
                        expanded.append(s)

    return expanded


# ============================================================
# HYBRID RETRIEVER
# ============================================================

class HybridRetriever:
    def __init__(self):

        self.semantic_embeddings = []
        self.embedding_vectors = {}
        self.firebase_vector_enabled = db is not None

        self.standards = []
        self.standards_by_number = {}
        self.standards_by_base = defaultdict(list)
        self.standards_by_title = []

        self.qco_links = []
        self.qco_by_number = defaultdict(list)
        self.qco_by_base = defaultdict(list)
        self.qco_status = "not_found"
        self.qco_error = None

        self.lims_tests_path = LIMS_TESTS_PATH
        self.structured_lims = StructuredLookupIndex(
            LIMS_TESTS_PATH,
            LIMS_LABS_PATH,
            STRUCTURED_LIMS_INDEX_PATH,
        )

        self._load_semantic_embeddings()
        self._load_standards()
        self._load_qco()
        self._load_lims_tests()

    # ========================================================
    # LOAD SEMANTIC EMBEDDINGS
    # ========================================================

    def _load_semantic_embeddings(self):

        print("Configuring Firebase semantic retrieval...")

        if db is None:

            print(
                "Firebase is not connected. "
                "Semantic retrieval is disabled."
            )

            self.firebase_vector_enabled = False

            return

        self.firebase_vector_enabled = True

        print(
            "Firebase semantic collection: "
            f"{FIRESTORE_COLLECTION}"
        )

        print(
            "Firebase vector field: "
            f"{FIRESTORE_VECTOR_FIELD} "
            f"({FIRESTORE_VECTOR_DIMENSIONS} dimensions)"
        )

    # ========================================================
    # EMBEDDING MODEL
    # ========================================================

    @classmethod
    def _get_embedding_model(cls):
        return load_embedding_model()

    @classmethod
    def load_embedding_model(cls):
        """Load the build-time model before the first semantic request."""

        return cls._get_embedding_model()

    # ========================================================
    # LOAD STANDARDS
    # ========================================================

    def _load_standards(self):

        print("Loading standards...")

        if not os.path.exists(
            STANDARDS_PATH
        ):

            print(
                "Standards file not found"
            )

            return

        try:

            with open(
                STANDARDS_PATH,
                "r",
                encoding="utf-8"
            ) as f:

                data = json.load(f)

            if isinstance(
                data,
                dict
            ):

                if "standards" in data:

                    data = data[
                        "standards"
                    ]

                else:

                    data = list(
                        data.values()
                    )

            if not isinstance(
                data,
                list
            ):

                data = []

            self.standards = data

            for item in self.standards:

                if not isinstance(
                    item,
                    dict
                ):
                    continue

                number = (
                    item.get(
                        "standard_number"
                    )
                    or item.get(
                        "is_number"
                    )
                    or item.get(
                        "number"
                    )
                )

                if not number:
                    continue

                normalized = (
                    self._normalize_is_number(
                        number
                    )
                )

                self.standards_by_number.setdefault(
                    normalized,
                    []
                ).append(
                    item
                )

                base_key = self._normalize_is_base(number)
                if base_key:
                    self.standards_by_base[base_key].append(item)

            self.standards_by_title = []

            for item in self.standards:

                if not isinstance(
                    item,
                    dict
                ):
                    continue

                title = (
                    item.get(
                        "title"
                    )
                    or ""
                )

                if not title:
                    continue

                number = (
                    item.get(
                        "standard_number"
                    )
                    or item.get(
                        "is_number"
                    )
                    or item.get(
                        "number"
                    )
                )

                self.standards_by_title.append({

                    "standard_number": number,

                    "title": title,

                    "department": (
                        item.get(
                            "department"
                        )
                    ),

                    "sectional_committee": (
                        item.get(
                            "sectional_committee"
                        )
                    ),

                    "document_id": (
                        item.get(
                            "document_id"
                        )
                    ),

                    "source": (
                        item.get(
                            "source"
                        )
                        or "BIS Standards Catalogue"
                    ),

                    "match_type": (
                        "standard_catalogue"
                    ),
                })

        except Exception as e:

            print(
                "Standards loading error:",
                repr(e)
            )

            traceback.print_exc()

            self.standards = []

    # ========================================================
    # LOAD QCO
    # ========================================================

    def _load_qco(self):

        print("Loading QCO relationships...")

        if not os.path.exists(
            QCO_LINKS_PATH
        ):

            print(
                "QCO links file not found; checking Firestore indexed QCO evidence"
            )
            if self._load_qco_from_firestore():
                return
            self.qco_status = "error"
            self.qco_error = "QCO relationship dataset is unavailable locally and in Firestore."
            return

        try:

            with open(
                QCO_LINKS_PATH,
                "r",
                encoding="utf-8"
            ) as f:

                data = json.load(f)

            if isinstance(
                data,
                dict
            ):

                if "links" in data:

                    data = data[
                        "links"
                    ]

                else:

                    data = list(
                        data.values()
                    )

            if not isinstance(
                data,
                list
            ):

                data = []

            self.qco_links = data
            self.qco_status = "supported" if data else "not_found"

            for item in data:

                if not isinstance(
                    item,
                    dict
                ):
                    continue

                values = item.get("matched_is_numbers") or []
                values = list(values) if isinstance(values, list) else [values]
                values.append(
                    item.get("standard_number")
                    or item.get("is_number")
                    or item.get("standard_id")
                )

                for number in values:
                    if not number:
                        continue

                    for normalized in self._identifier_keys(number):
                        self.qco_by_number[normalized].append(item)

                    base_key = self._normalize_is_base(number)
                    if base_key:
                        self.qco_by_base[base_key].append(item)

        except Exception as e:

            print(
                "QCO loading error:",
                repr(e)
            )

            traceback.print_exc()

            self.qco_links = []
            self.qco_status = "error"
            self.qco_error = f"{type(e).__name__}: {e}"

    def _load_qco_from_firestore(self):
        if db is None:
            return False

        try:
            from google.cloud.firestore_v1.base_query import FieldFilter

            documents = db.collection(FIRESTORE_COLLECTION).where(
                filter=FieldFilter("document_type", "==", "standard_qco")
            ).stream()
            for document in documents:
                data = document.to_dict() or {}
                text = data.get("text") or ""
                matched = extract_is_numbers(text)
                if not matched:
                    continue
                document_id = data.get("document_id") or document.id
                m_rel = re.search(r"Relationship:\s*([^\n\r]+?)(?=\s+QCO Document:|\s+Evidence:|$)", text, re.IGNORECASE)
                relationship = m_rel.group(1).strip() if m_rel else "QCO regulatory order"
                m_qco_doc = re.search(r"QCO Document:\s*([^\n\r]+?)(?=\s+Evidence:|$)", text, re.IGNORECASE)
                qco_doc_id = m_qco_doc.group(1).strip() if m_qco_doc else document_id
                m_ev = re.search(r"Evidence:\s*(.*)", text, re.IGNORECASE | re.DOTALL)
                evidence_text = m_ev.group(1).strip() if m_ev else text

                for number in matched:
                    self.qco_links.append({
                        "standard_number": number,
                        "qco_document_id": qco_doc_id,
                        "relationship": relationship,
                        "matched_is_numbers": matched,
                        "evidence": evidence_text,
                        "source": "BIS Firestore Knowledge Base",
                        "source_url": QCO_OFFICIAL_URL,
                        "match_type": "qco_relationship",
                    })

            if not self.qco_links:
                return False

            self.qco_status = "supported"
            for item in self.qco_links:
                for number in item.get("matched_is_numbers", []):
                    for normalized in self._identifier_keys(number):
                        self.qco_by_number[normalized].append(item)
                    base_key = self._normalize_is_base(number)
                    if base_key:
                        self.qco_by_base[base_key].append(item)
            print(f"Firestore indexed QCO relationships: {len(self.qco_links)}")
            return True
        except Exception as exc:
            self.qco_error = f"{type(exc).__name__}: {exc}"
            print(f"Firestore QCO retrieval error: {self.qco_error}")
            return False

    # ========================================================
    # LOAD LIMS TESTS
    # ========================================================

    def _load_lims_tests(self):
        # Log the actual SQLite index availability (which is what matters for lookups)
        # rather than the normalized JSON source file availability.
        sqlite_path = self.structured_lims.index_path
        if sqlite_path.is_file():
            size_mb = sqlite_path.stat().st_size / 1_048_576
            print(
                f"LIMS: SQLite index found ({size_mb:.1f} MB) — {sqlite_path}"
            )
        elif os.path.isfile(self.lims_tests_path):
            print(
                "LIMS: SQLite index absent but source JSON found "
                f"({self.lims_tests_path}) — index will be built on first request."
            )
        else:
            print(
                "LIMS: neither SQLite index nor source JSON is present. "
                f"Index path: {sqlite_path}. "
                "Set LIMS_DB_URL and run scripts/download_lims_db.py during the "
                "Render build, or populate a Firestore LIMS collection."
            )

    # ========================================================
    # IS NUMBER NORMALIZATION
    # ========================================================

    @staticmethod
    def _normalize_is_number(
        value
    ):
        keys = StructuredLookupIndex.identifier_keys(value)
        return StructuredLookupIndex.primary_key(value) if keys else ""

    @staticmethod
    def _normalize_is_base(value):
        keys = StructuredLookupIndex.identifier_keys(value)
        if not keys:
            return ""
        return min(keys, key=lambda key: (key.count(":"), len(key)))

    @staticmethod
    def _identifier_keys(value):
        return StructuredLookupIndex.identifier_keys(value)

    # ========================================================
    # FIREBASE SEMANTIC SEARCH
    # ========================================================

    def semantic_search(
        self,
        query,
        limit=8
    ):

        if not self.firebase_vector_enabled or db is None:
            print("Semantic search skipped: Firebase vector retrieval disabled or Firestore db is None.")
            return []

        print()
        print("========== FIREBASE SEMANTIC SEARCH ==========")
        print("Query:", _safe_str(query))
        print("Collection:", FIRESTORE_COLLECTION)

        try:
            model = self._get_embedding_model()
            from google.cloud.firestore_v1.base_vector_query import DistanceMeasure
            from google.cloud.firestore_v1.vector import Vector

            # Step 1: Query expansion & concept extraction
            expanded_terms = expand_query_terms(query)
            concept = extract_product_concept(query)
            if expanded_terms:
                print("Query expansion:", expanded_terms)
            if concept:
                print("Product concept:", concept)

            # Step 2: Broad Candidate Retrieval from Firestore
            # Pull a broad pool of candidates so semantic matches survive
            primary_k = max(int(limit) * 6, 60)
            candidate_chunks = {}

            # Primary vector query
            query_vector = model.encode(query)
            primary_docs = db.collection(FIRESTORE_COLLECTION).find_nearest(
                vector_field=FIRESTORE_VECTOR_FIELD,
                query_vector=Vector(query_vector),
                distance_measure=DistanceMeasure.COSINE,
                limit=primary_k,
                distance_result_field="vector_distance"
            ).stream()

            for doc in primary_docs:
                data = doc.to_dict() or {}
                cid = data.get("chunk_id") or doc.id
                dist = data.get("vector_distance")
                try:
                    dist = float(dist) if dist is not None else 1.0
                except (TypeError, ValueError):
                    dist = 1.0
                data["_distance"] = dist
                data["_similarity"] = max(0.0, 1.0 - dist)
                candidate_chunks[cid] = data

            # If we have expanded terms, query Firestore with the primary expanded term for additional candidates
            if expanded_terms:
                exp_phrase = expanded_terms[0]
                try:
                    exp_vector = model.encode(exp_phrase)
                    exp_docs = db.collection(FIRESTORE_COLLECTION).find_nearest(
                        vector_field=FIRESTORE_VECTOR_FIELD,
                        query_vector=Vector(exp_vector),
                        distance_measure=DistanceMeasure.COSINE,
                        limit=35,
                        distance_result_field="vector_distance"
                    ).stream()

                    for doc in exp_docs:
                        data = doc.to_dict() or {}
                        cid = data.get("chunk_id") or doc.id
                        dist = data.get("vector_distance")
                        try:
                            dist = float(dist) if dist is not None else 1.0
                        except (TypeError, ValueError):
                            dist = 1.0
                        sim = max(0.0, 1.0 - dist)
                        if cid in candidate_chunks:
                            if sim > candidate_chunks[cid]["_similarity"]:
                                candidate_chunks[cid]["_similarity"] = sim
                                candidate_chunks[cid]["_distance"] = dist
                        else:
                            data["_distance"] = dist
                            data["_similarity"] = sim
                            candidate_chunks[cid] = data
                except Exception as exp_err:
                    print(f"Expanded vector search notice: {exp_err}")

            print(f"Retrieved candidate chunks pool: {len(candidate_chunks)}")

            # Step 3: Parse chunk fields & Standard-Level Aggregation
            standards_map = {}

            # Prepare token sets for lexical & title relevance
            query_tokens = set(re.findall(r"\w+", query.lower()))
            concept_tokens = set(re.findall(r"\w+", concept.lower())) if concept else set()
            expanded_tokens = set(re.findall(r"\w+", " ".join(expanded_terms).lower()))
            all_search_tokens = query_tokens | concept_tokens | expanded_tokens
            meaningful_search_tokens = {
                t for t in all_search_tokens
                if len(t) > 2 and t not in {"the", "and", "for", "with", "what", "which", "are", "under", "bis", "standard", "standards"}
            }

            for cid, data in candidate_chunks.items():
                chunk_text = data.get("text") or ""
                metadata = data.get("metadata") or {}
                if not isinstance(metadata, dict):
                    metadata = {}

                # Parse missing fields from text
                std_num = data.get("standard_number") or metadata.get("standard_number") or ""
                if not std_num:
                    m_is = re.search(r"Indian Standard:\s*([^T\n]+?)(?=\s+Title:|$)", chunk_text, re.IGNORECASE)
                    if m_is:
                        std_num = m_is.group(1).strip()
                    else:
                        extracted = extract_is_numbers(chunk_text)
                        if extracted:
                            std_num = extracted[0]

                title = data.get("title") or metadata.get("title") or ""
                if not title:
                    m_title = re.search(r"Title:\s*(.*?)(?=\s+(?:Department|Sectional|Type|Published|Standard Name):|$)", chunk_text, re.IGNORECASE)
                    if m_title:
                        title = m_title.group(1).strip()

                dept = metadata.get("department") or ""
                if not dept:
                    m_dept = re.search(r"Department:\s*(.*?)(?=\s+(?:Sectional|Type|Published|Standard Name):|$)", chunk_text, re.IGNORECASE)
                    if m_dept:
                        dept = m_dept.group(1).strip()

                sec = metadata.get("sectional_committee") or ""
                if not sec:
                    m_sec = re.search(r"Sectional Committee:\s*(.*?)(?=\s+(?:Type|Published|Standard Name):|$)", chunk_text, re.IGNORECASE)
                    if m_sec:
                        sec = m_sec.group(1).strip()

                pub = metadata.get("published_on") or ""
                if not pub:
                    m_pub = re.search(r"Published On:\s*([0-9\-]+)", chunk_text, re.IGNORECASE)
                    if m_pub:
                        pub = m_pub.group(1).strip()

                parsed_chunk = {
                    "chunk_id": cid,
                    "document_id": data.get("document_id") or cid,
                    "document_type": data.get("document_type") or "standard",
                    "text": chunk_text,
                    "standard_number": std_num,
                    "title": title,
                    "department": dept,
                    "sectional_committee": sec,
                    "published_on": pub,
                    "metadata": metadata,
                    "similarity": data.get("_similarity", 0.0),
                    "distance": data.get("_distance", 1.0),
                    "match_type": "firebase_semantic",
                }

                # Key by standard number for standard-level aggregation
                std_key = std_num.upper().replace(" ", "").replace(":", "").replace("-", "") if std_num else cid
                if std_key not in standards_map:
                    standards_map[std_key] = {
                        "standard_number": std_num,
                        "title": title,
                        "department": dept,
                        "sectional_committee": sec,
                        "published_on": pub,
                        "chunks": [parsed_chunk],
                        "best_similarity": parsed_chunk["similarity"],
                        "best_chunk": parsed_chunk,
                        "document_id": parsed_chunk["document_id"],
                    }
                else:
                    entry = standards_map[std_key]
                    entry["chunks"].append(parsed_chunk)
                    if parsed_chunk["similarity"] > entry["best_similarity"]:
                        entry["best_similarity"] = parsed_chunk["similarity"]
                        entry["best_chunk"] = parsed_chunk
                    if not entry["title"] and title:
                        entry["title"] = title
                    if not entry["department"] and dept:
                        entry["department"] = dept

            # Step 4: Hybrid Ranking Strategy
            scored_standards = []

            for std_key, entry in standards_map.items():
                title_lower = entry["title"].lower()
                title_tokens = set(re.findall(r"\w+", title_lower))
                chunks_text_combined = " ".join(c["text"] for c in entry["chunks"]).lower()
                chunks_tokens = set(re.findall(r"\w+", chunks_text_combined))

                # 1. Semantic score with bonus for multiple confirming chunks
                s_semantic = entry["best_similarity"]
                chunk_count = len(entry["chunks"])
                s_semantic = min(1.0, s_semantic + 0.02 * min(chunk_count - 1, 3))

                # 2. Title relevance
                if meaningful_search_tokens and title_tokens:
                    title_overlap = len(meaningful_search_tokens & title_tokens)
                    s_title = min(1.0, title_overlap / max(1, min(len(meaningful_search_tokens), 3)))
                else:
                    s_title = 0.0

                # 3. Lexical relevance in chunk text
                if meaningful_search_tokens and chunks_tokens:
                    lexical_overlap = len(meaningful_search_tokens & chunks_tokens)
                    s_lexical = min(1.0, lexical_overlap / max(1, len(meaningful_search_tokens)))
                else:
                    s_lexical = 0.0

                # 4. Product concept relevance
                s_product = 0.0
                if concept and concept in title_lower:
                    s_product = 1.0
                elif concept_tokens and (concept_tokens & title_tokens):
                    s_product = 0.7
                elif concept and concept in chunks_text_combined:
                    s_product = 0.4

                # 5. Exact match / phrase match boost (BOOST only, not requirement)
                s_boost = 0.0
                if concept and len(concept) > 3 and concept in title_lower:
                    s_boost = 0.20
                for exp_t in expanded_terms:
                    if exp_t in title_lower:
                        s_boost = max(s_boost, 0.25)
                        break

                final_score = (
                    0.45 * s_semantic
                    + 0.25 * s_title
                    + 0.15 * s_lexical
                    + 0.15 * s_product
                    + s_boost
                )

                entry["final_score"] = final_score
                scored_standards.append(entry)

            # Sort by hybrid final_score descending
            scored_standards.sort(key=lambda s: s["final_score"], reverse=True)

            # Step 5: Format top aggregated results
            final_results = []
            target_limit = min(max(int(limit), 5), 15)

            for entry in scored_standards[:target_limit]:
                best_c = entry["best_chunk"]
                std_item = {
                    "chunk_id": best_c["chunk_id"],
                    "document_id": entry["document_id"],
                    "document_type": "standard",
                    "text": best_c["text"],
                    "standard_number": entry["standard_number"],
                    "title": entry["title"],
                    "source": "BIS Firestore Knowledge Base",
                    "department": entry["department"],
                    "sectional_committee": entry["sectional_committee"],
                    "published_on": entry["published_on"],
                    "metadata": best_c["metadata"],
                    "distance": best_c["distance"],
                    "similarity": entry["best_similarity"],
                    "score": entry["final_score"],
                    "match_type": "firebase_semantic",
                }
                final_results.append(std_item)

            print(f"Top aggregated semantic standards: {len(final_results)}")
            for idx, item in enumerate(final_results[:5], 1):
                std_num = _safe_str(item.get('standard_number'))
                std_ttl = _safe_str(item.get('title'))
                print(f"  {idx}. {std_num} | {std_ttl} (score={item.get('score', 0):.3f}, sim={item.get('similarity', 0):.3f})")

            print("========== FIREBASE SEARCH COMPLETE ==========")
            print()
            return final_results

        except Exception as e:

            print()
            print(
                "!!!!!!!!!! FIREBASE SEMANTIC SEARCH FAILED !!!!!!!!!!"
            )

            print(
                "Exception type:",
                type(e).__name__
            )

            print(
                "Exception:",
                _safe_str(repr(e))
            )

            print(
                "Query:",
                _safe_str(repr(query))
            )

            print(
                "Collection:",
                FIRESTORE_COLLECTION
            )

            print(
                "Vector field:",
                FIRESTORE_VECTOR_FIELD
            )

            print(
                "Expected dimensions:",
                FIRESTORE_VECTOR_DIMENSIONS
            )

            traceback.print_exc()

            print(
                "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
            )
            print()

            # IMPORTANT:
            # Do not silently hide this failure.
            raise RuntimeError(
                "Firebase semantic retrieval failed: "
                f"{type(e).__name__}: {e}"
            ) from e

    # ========================================================
    # EXACT STANDARD SEARCH
    # ========================================================

    def exact_standards(
        self,
        is_numbers
    ):

        results = []
        seen = set()

        for number in is_numbers:
            keys = self._identifier_keys(number)
            base_key = self._normalize_is_base(number)
            candidate_items = []
            for key in keys:
                candidate_items.extend(self.standards_by_number.get(key, []))
            if base_key:
                candidate_items.extend(self.standards_by_base.get(base_key, []))

            # Query Firestore standard_chunks_local directly for the IS number
            if db is not None:
                m = re.search(r'(\d+)', number)
                num = m.group(1) if m else ""
                clean_num = number.replace("Indian Standard:", "").strip()
                prefixes = []
                if num:
                    prefixes.extend([
                        f"Indian Standard: IS {num}:",
                        f"Indian Standard: IS {num} ",
                        f"Indian Standard: IS {num}(",
                        f"Indian Standard: IS/IEC {num}",
                        f"Indian Standard: IS/ISO {num}",
                    ])
                if clean_num:
                    prefixes.append(f"Indian Standard: {clean_num}")

                for prefix in prefixes:
                    try:
                        docs = db.collection(FIRESTORE_COLLECTION).where("text", ">=", prefix).where("text", "<=", prefix + "\uf8ff").limit(10).stream()
                        for doc in docs:
                            data = doc.to_dict() or {}
                            metadata = data.get("metadata") or {}
                            if not isinstance(metadata, dict):
                                metadata = {}
                            text = data.get("text") or ""

                            std_num = data.get("standard_number") or metadata.get("standard_number")
                            m_is = re.search(r"Indian Standard:\s*(.+?)\s+Title:", text, re.IGNORECASE)
                            if not m_is:
                                m_is = re.search(r"Indian Standard:\s*([^T\n]+?)(?=\s+Title:|$)", text, re.IGNORECASE)
                            if m_is:
                                std_num = m_is.group(1).strip()

                            title = data.get("title") or metadata.get("title")
                            m_t = re.search(r"Title:\s*(.+?)\s+Department:", text, re.IGNORECASE)
                            if not m_t:
                                m_t = re.search(r"Title:\s*(.*?)(?=\s+(?:Department|Sectional|Type|Published|Standard Name):|$)", text, re.IGNORECASE)
                            if m_t:
                                title = m_t.group(1).strip()

                            dept = data.get("department") or metadata.get("department")
                            m_d = re.search(r"Department:\s*(.+?)\s+Sectional Committee:", text, re.IGNORECASE)
                            if not m_d:
                                m_d = re.search(r"Department:\s*(.*?)(?=\s+(?:Sectional|Type|Published|Standard Name):|$)", text, re.IGNORECASE)
                            if m_d:
                                dept = m_d.group(1).strip()

                            sec = data.get("sectional_committee") or metadata.get("sectional_committee")
                            m_s = re.search(r"Sectional Committee:\s*(.+?)\s+Type:", text, re.IGNORECASE)
                            if not m_s:
                                m_s = re.search(r"Sectional Committee:\s*(.*?)(?=\s+(?:Type|Published|Standard Name):|$)", text, re.IGNORECASE)
                            if m_s:
                                sec = m_s.group(1).strip()

                            pub = data.get("published_on") or metadata.get("published_on") or data.get("year") or metadata.get("year")
                            m_p = re.search(r"Published On:\s*([0-9\-]+)", text, re.IGNORECASE)
                            if not m_p:
                                m_p = re.search(r"Published On:\s*(.*?)(?=\s+(?:Standard Name|Type):|$)", text, re.IGNORECASE)
                            if m_p:
                                pub = m_p.group(1).strip()

                            candidate_items.append({
                                "chunk_id": data.get("chunk_id") or doc.id,
                                "document_id": data.get("document_id"),
                                "standard_id": data.get("document_id"),
                                "standard_number": std_num or number,
                                "title": title,
                                "department": dept,
                                "sectional_committee": sec,
                                "published_on": pub,
                                "year": pub,
                                "text": text,
                                "source": "BIS Firestore Knowledge Base",
                                "source_url": data.get("source_url") or metadata.get("source_url"),
                                "document_url": data.get("document_url") or metadata.get("document_url"),
                                "distance": 0.0,
                                "similarity": 1.0,
                                "match_type": "exact_standard"
                            })
                    except Exception as err:
                        print(f"Error querying exact IS {number} from Firestore: {err}")

            for item in candidate_items:
                identity = (
                    item.get("standard_id")
                    or item.get("document_id")
                    or item.get("chunk_id")
                    or item.get("standard_number")
                    or id(item)
                )
                if identity in seen:
                    continue
                seen.add(identity)
                result = dict(item)
                result["match_type"] = "exact_standard"
                results.append(result)

        return self._deduplicate_results(
            results
        )

    # ========================================================
    # STANDARD KEYWORD SEARCH
    # ========================================================

    def standard_keyword_search(
        self,
        query,
        limit=8
    ):

        normalized_query = (
            normalize_search_text(
                query
            )
        )

        if not normalized_query:
            return []

        stop_words = {
            "bis",
            "standard",
            "standards",
            "indian",
            "on",
            "for",
            "the",
            "and",
            "of",
            "related",
            "test",
            "tests",
            "testing",
            "laboratory",
            "laboratories",
            "lab",
            "required",
            "requirements",
        }
        query_tokens = {
            token
            for token in normalized_query.split()
            if token not in stop_words
        }

        scored = []

        for item in self.standards_by_title:

            title = (
                item.get(
                    "title"
                )
                or ""
            )

            normalized_title = (
                normalize_search_text(
                    title
                )
            )

            title_tokens = set(
                normalized_title.split()
            )

            overlap = len(
                query_tokens
                & title_tokens
            )

            if overlap == 0:
                continue

            score = overlap / max(
                len(query_tokens),
                1
            )

            result = dict(
                item
            )

            result[
                "keyword_score"
            ] = score

            result[
                "match_type"
            ] = "keyword_standard"

            scored.append(
                result
            )

        scored.sort(
            key=lambda x: x.get(
                "keyword_score",
                0
            ),
            reverse=True
        )

        return scored[:limit]

    # ========================================================
    # QCO SEARCH
    # ========================================================

    def qco_search(
        self,
        is_numbers
    ):

        results = []

        for number in is_numbers:
            keys = self._identifier_keys(number)
            base_key = self._normalize_is_base(number)
            candidate_items = []
            for key in keys:
                candidate_items.extend(self.qco_by_number.get(key, []))
            if base_key:
                candidate_items.extend(self.qco_by_base.get(base_key, []))

            for item in candidate_items:
                result = dict(item)
                result["match_type"] = "qco_relationship"
                result["source_url"] = result.get("source_url") or QCO_OFFICIAL_URL
                results.append(result)

        return self._deduplicate_results(
            results
        )

    def qco_product_search(self, query, limit=30):
        terms = {
            token
            for token in normalize_search_text(query).split()
            if len(token) > 2
            and token not in {
                "bis", "qco", "quality", "control", "order",
                "orders", "for", "the", "and", "related", "on",
            }
        }
        if not terms:
            return []

        scored = []
        for item in self.qco_links:
            standard_number = item.get("standard_number") or ""
            standard_items = self.standards_by_number.get(
                self._normalize_is_number(standard_number), []
            )
            title = " ".join(
                str(standard.get("title") or "")
                for standard in standard_items
            )
            evidence = " ".join(
                str(item.get(field) or "")
                for field in ("relationship", "evidence", "product", "category")
            )
            haystack = normalize_search_text(f"{title} {evidence}")
            overlap = len(terms & set(haystack.split()))
            if overlap:
                result = dict(item)
                result["match_type"] = "qco_relationship"
                scored.append((overlap, result))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return self._deduplicate_results(
            [item for _, item in scored[:limit]]
        )

    def lims_search(self, is_numbers, test_limit=50, lab_limit=20):
        """Return verified LIMS tests and laboratories for standard identifiers."""
        return self.structured_lims.lookup(
            is_numbers,
            test_limit=test_limit,
            lab_limit=lab_limit,
        )

    # ========================================================
    # LAB SEARCH
    # ========================================================

    def lab_search(
        self,
        is_numbers,
        limit=20
    ):

        indexed = self.lims_search(
            is_numbers,
            test_limit=max(limit, 50),
            lab_limit=limit,
        )
        return indexed.get("laboratories", [])

    # ========================================================
    # TEST SEARCH
    # ========================================================

    def test_search(
        self,
        is_numbers,
        limit=50
    ):

        indexed = self.lims_search(
            is_numbers,
            test_limit=limit,
            lab_limit=20,
        )
        return indexed.get("tests", [])

    # ========================================================
    # DEDUPLICATION
    # ========================================================

    @staticmethod
    def _deduplicate_results(
        results
    ):

        seen = set()
        output = []

        for item in results:

            try:

                key = json.dumps(
                    item,
                    sort_keys=True,
                    ensure_ascii=False,
                    default=str
                )

            except Exception:

                key = str(
                    item
                )

            if key in seen:
                continue

            seen.add(
                key
            )

            output.append(
                item
            )

        return output

    # ========================================================
    # MAIN SEARCH
    # ========================================================

    def search(
        self,
        query,
        semantic_limit=8,
        lab_limit=20
    ):

        is_numbers = extract_is_numbers(
            query
        )

        intent = detect_intent(
            query
        )

        semantic = []
        exact = []
        qco = []
        labs = []
        tests = []

        print()
        print(
            "========== HYBRID SEARCH =========="
        )
        print(
            "Query:",
            _safe_str(query)
        )
        print(
            "Intent:",
            intent
        )
        print(
            "IS numbers:",
            is_numbers
        )

        # Retrieve general BIS knowledge for every in-scope intent. The
        # structured lookups below remain deterministic and evidence-backed.
        discovery_limit = max(int(semantic_limit), 20)
        keyword_limit = max(int(semantic_limit), 50)
        semantic = self.semantic_search(
            query,
            discovery_limit
        )

        exact = self.exact_standards(
            is_numbers
        )

        if not is_numbers:
            exact.extend(
                self.standard_keyword_search(
                    query,
                    keyword_limit
                )
            )
        exact = self._deduplicate_results(exact)

        lookup_identifiers = list(is_numbers)
        if not is_numbers:
            for item in exact + semantic:
                identifier = (
                    item.get("standard_number")
                    or item.get("is_number")
                    or (item.get("metadata") or {}).get("standard_number")
                    or (item.get("metadata") or {}).get("is_number")
                )
                if identifier and identifier not in lookup_identifiers:
                    lookup_identifiers.append(identifier)

        qco = self.qco_search(lookup_identifiers)
        if not is_numbers and intent == "qco":
            qco.extend(self.qco_product_search(query))
            qco = self._deduplicate_results(qco)
        lims = self.lims_search(
            lookup_identifiers,
            test_limit=50,
            lab_limit=lab_limit,
        )
        tests = lims.get("tests", [])
        labs = lims.get("laboratories", [])

        standards_list = list(exact)
        seen_numbers = {
            s.get("standard_number") or (s.get("metadata") or {}).get("standard_number")
            for s in standards_list
            if (s.get("standard_number") or (s.get("metadata") or {}).get("standard_number"))
        }
        for item in semantic:
            s_num = (
                item.get("standard_number")
                or item.get("is_number")
                or (item.get("metadata") or {}).get("standard_number")
                or (item.get("metadata") or {}).get("is_number")
            )
            if s_num and s_num not in seen_numbers:
                seen_numbers.add(s_num)
                std_item = dict(item)
                std_item["standard_number"] = s_num
                if not std_item.get("title"):
                    std_item["title"] = (item.get("metadata") or {}).get("title") or item.get("title")
                standards_list.append(std_item)

        if not exact:
            exact = list(standards_list)

        result = {
            "query": query,
            "intent": intent,
            "is_numbers": is_numbers,
            "semantic": semantic,
            "exact_standards": standards_list,
            "qco": qco,
            "labs": labs,
            "tests": tests,
            "standards": standards_list,
            "knowledge": semantic,
            "laboratories": labs,
            "qcos": qco,
            "structured_status": lims.get("status", "not_found"),
            "structured_error": lims.get("error"),
            "qco_status": self.qco_status,
            "qco_error": self.qco_error,
        }

        print(
            "Semantic results:",
            len(semantic)
        )

        print(
            "Exact standards:",
            len(exact)
        )

        print(
            "QCO results:",
            len(qco)
        )

        print(
            "Lab results:",
            len(labs)
        )

        print(
            "Test results:",
            len(tests)
        )

        print(
            "========== HYBRID SEARCH COMPLETE =========="
        )
        print()

        return result


# ============================================================
# GLOBAL RETRIEVER
# ============================================================

try:

    hybrid_retriever = HybridRetriever()

except Exception as e:

    print(
        "Hybrid retriever initialization failed:",
        repr(e)
    )

    traceback.print_exc()

    hybrid_retriever = None


# ============================================================
# PUBLIC SEARCH FUNCTION
# ============================================================

def search(
    query,
    semantic_limit=8,
    lab_limit=20
):

    if hybrid_retriever is None:

        return {
            "query": query,
            "intent": detect_intent(
                query
            ),
            "is_numbers": extract_is_numbers(
                query
            ),
            "semantic": [],
            "exact_standards": [],
            "qco": [],
            "labs": [],
            "tests": [],
            "standards": [],
            "knowledge": [],
            "laboratories": [],
            "qcos": [],
            "structured_status": "error",
            "structured_error": "Hybrid retriever is unavailable.",
            "qco_status": "error",
            "qco_error": "Hybrid retriever is unavailable.",
        }

    return hybrid_retriever.search(
        query,
        semantic_limit,
        lab_limit
    )


# ============================================================
# DIRECT TEST
# ============================================================

if __name__ == "__main__":

    retriever = HybridRetriever()

    print()
    print("=" * 70)
    print("StandIQ Hybrid Retriever")
    print("=" * 70)

    test_query = (
        "Which BIS standard applies to composite cement?"
    )

    print()
    print("AUTOMATIC TEST:")
    print(test_query)
    print()

    print(
        "Intent:",
        detect_intent(
            test_query
        )
    )

    print()

    keyword_results = (
        retriever.standard_keyword_search(
            test_query,
            10
        )
    )

    print(
        "Keyword standard results:"
    )

    if not keyword_results:

        print(
            "NO RESULTS"
        )

    else:

        for index, item in enumerate(
            keyword_results,
            1
        ):

            print(
                f"{index}. "
                f"{item.get('standard_number')} "
                f"| "
                f"{item.get('title')} "
                f"| "
                f"score={item.get('keyword_score')} "
                f"| "
                f"{item.get('match_type')}"
            )

    print()
    print("=" * 70)
    print("Interactive mode")
    print("Type 'exit' to quit.")
    print("=" * 70)

    while True:

        try:

            query = input(
                "\nEnter query: "
            ).strip()

        except (
            EOFError,
            KeyboardInterrupt
        ):

            print()
            break

        if query.lower() == "exit":
            break

        if not query:
            continue

        result = retriever.search(
            query
        )

        print()
        print("=== INTENT ===")
        print(result["intent"])

        print()
        print("=== IS NUMBERS ===")
        print(result["is_numbers"])

        print()
        print("=== STANDARDS ===")

        standards = result[
            "exact_standards"
        ]

        if not standards:

            print(
                "No standards found."
            )

        else:

            for item in standards[:10]:

                print(
                    item.get(
                        "standard_number"
                    ),
                    "|",
                    item.get(
                        "title"
                    ),
                    "|",
                    item.get(
                        "match_type"
                    ),
                    "|",
                    item.get(
                        "keyword_score",
                        ""
                    )
                )

        print()
        print("=== SEMANTIC RESULTS ===")

        if not result["semantic"]:

            print(
                "No semantic results."
            )

        else:

            for i, item in enumerate(
                result["semantic"],
                1
            ):

                print(
                    f"{i}. "
                    f"{item.get('similarity', 0):.4f} | "
                    f"{item.get('document_type')} | "
                    f"{item.get('standard_number')} | "
                    f"{item.get('title')}"
                )

        print()
        print("=== QCO ===")

        if not result["qco"]:

            print(
                "No QCO results."
            )

        else:

            for item in result["qco"]:

                print(
                    item.get(
                        "standard_number"
                    ),
                    "|",
                    item.get(
                        "relationship"
                    ),
                    "|",
                    item.get(
                        "qco_document_id"
                    )
                )

        print()
        print("=== LABS ===")

        if not result["labs"]:

            print(
                "No laboratory results."
            )

        else:

            for item in result["labs"]:

                print(
                    item.get(
                        "lab_name"
                    ),
                    "|",
                    item.get(
                        "lab_code"
                    ),
                    "|",
                    item.get(
                        "standard_number"
                    ),
                    "|",
                    item.get(
                        "product"
                    )
                )

        print()
        print("=== TESTS ===")

        if not result["tests"]:

            print(
                "No testing results."
            )

        else:

            for item in result["tests"][:10]:

                print(
                    item.get(
                        "standard_number"
                    ),
                    "|",
                    item.get(
                        "product"
                    ),
                    "|",
                    item.get(
                        "clause"
                    )
                )