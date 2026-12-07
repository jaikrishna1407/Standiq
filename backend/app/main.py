import os
import re

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google.cloud.firestore_v1 import SERVER_TIMESTAMP

from app.firebase import db
from app.hybrid_retrieval import hybrid_retriever
from app.generation import generate_answer
from app.scope import is_bis_related, get_scope_response
from app.language import detect_language, prepare_retrieval_query

from app.auth.dependencies import get_current_user
from app.auth.dependencies import get_optional_current_user

from app.routes.consultancies import router as consultancies_router
from app.routes.consultations import router as consultations_router
from app.routes.chat import router as chat_router
from app.routes.feedback import router as feedback_router
from app.routes.history import router as history_router
from app.routes.admin import router as admin_router




# ============================================================
# FASTAPI APP
# ============================================================

app = FastAPI(
    title="StandIQ API",
    description="BIS Intelligent Assistant Backend",
    version="1.0.0"
)


# ============================================================
# CORS CONFIGURATION
# ============================================================

configured_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",

        # Vercel production domains
        "https://frontend-wheat-two-63.vercel.app",
        "https://frontend-4fu51zl5s-haha-24d2.vercel.app",
        "https://frontend-haha-24d2.vercel.app",
    ] + configured_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



# ============================================================
# ROUTERS
# ============================================================

app.include_router(consultancies_router)
app.include_router(consultations_router)
app.include_router(chat_router)
app.include_router(feedback_router)
app.include_router(history_router)
app.include_router(admin_router)


# ============================================================
# REQUEST MODELS
# ============================================================

class SearchRequest(BaseModel):
    query: str
    limit: int = 5
    language: str | None = None


# ============================================================
# BASIC ENDPOINTS
# ============================================================

@app.get("/")
def root():
    return {
        "message": "StandIQ backend is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


# ============================================================
# FIREBASE CONNECTION TEST
# ============================================================

@app.get("/firebase-test")
def firebase_test():

    if not db:
        return {
            "firebase": "disconnected",
            "firestore": "disconnected",
            "reason": "No credentials configured"
        }

    test_ref = db.collection("system").document("connection_test")

    test_ref.set({
        "status": "connected"
    })

    return {
        "firebase": "connected",
        "firestore": "connected"
    }


# ============================================================
# STANDIQ SEARCH / RAG ENDPOINT
# ============================================================

def normalize_hybrid_results(hybrid_results):
    normalized = []

    for item in hybrid_results.get("exact_standards", []):
        normalized.append({
            "standard_number": item.get("standard_number"),
            "part": item.get("part"),
            "year": item.get("published_on"),
            "title": item.get("title"),
            "source": item.get("source", "BIS Standards Catalogue"),
            "department": item.get("department"),
            "sectional_committee": item.get("sectional_committee"),
            "lab_name": None,
            "lab_code": None,
            "product": None,
            "clause": None,
            "testing_charge": None,
            "qco_document_id": None,
            "relationship": None,
            "order_number": None,
            "order_date": None,
            "scheme": None,
            "mandatory_qco": None,
            "status": None,
            "document_url": None,
            "source_url": None,
            "distance": None
        })

    for item in hybrid_results.get("semantic", []):
        metadata = item.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}

        normalized.append({
            "standard_number": (
                item.get("standard_number")
                or metadata.get("standard_number")
                or metadata.get("is_number")
                or metadata.get("indian_standard_no")
            ),
            "part": item.get("part") or metadata.get("part"),
            "section": item.get("section") or metadata.get("section"),
            "year": (
                item.get("published_on")
                or metadata.get("published_on")
                or metadata.get("year")
            ),
            "title": (
                item.get("title")
                or metadata.get("title")
                or metadata.get("standard_name")
            ),
            "source": item.get("source") or metadata.get("source") or "BIS Firestore Knowledge Base",
            "department": item.get("department") or metadata.get("department"),
            "sectional_committee": (
                item.get("sectional_committee")
                or metadata.get("sectional_committee")
            ),
            "product_category": item.get("product_category") or metadata.get("product_category"),
            "industry": item.get("industry") or metadata.get("industry"),
            "lab_name": None,
            "lab_code": None,
            "product": None,
            "clause": metadata.get("clause"),
            "testing_charge": None,
            "qco_document_id": None,
            "relationship": None,
            "order_number": None,
            "order_date": None,
            "scheme": item.get("scheme") or metadata.get("scheme"),
            "mandatory_qco": item.get("mandatory_qco") or metadata.get("mandatory_qco"),
            "status": item.get("status") or metadata.get("status"),
            "document_url": item.get("document_url") or metadata.get("document_url"),
            "source_url": item.get("source_url") or metadata.get("source_url"),
            "distance": item.get("distance"),
            "similarity": item.get("similarity"),
            "match_type": item.get("match_type", "firebase_semantic"),
            "chunk_id": item.get("chunk_id"),
            "document_id": item.get("document_id"),
            "text": item.get("text") or ""
        })

    for item in hybrid_results.get("qco", []):
        normalized.append({
            "standard_number": item.get("standard_number"),
            "part": None,
            "year": None,
            "title": None,
            "source": item.get("source", "BIS QCO data"),
            "department": None,
            "sectional_committee": None,
            "lab_name": None,
            "lab_code": None,
            "product": None,
            "clause": None,
            "testing_charge": None,
            "qco_document_id": item.get("qco_document_id"),
            "relationship": item.get("relationship"),
            "order_number": item.get("order_number"),
            "order_date": item.get("order_date"),
            "scheme": None,
            "mandatory_qco": None,
            "status": None,
            "document_url": None,
            "source_url": None,
            "distance": None,
            "evidence": item.get("evidence"),
            "confidence": item.get("confidence"),
            "matched_is_numbers": item.get("matched_is_numbers")
        })

    for item in hybrid_results.get("labs", []):
        normalized.append({
            "standard_number": item.get("standard_number"),
            "part": None,
            "year": None,
            "title": None,
            "source": item.get("source", "BIS LIMS"),
            "department": None,
            "sectional_committee": None,
            "lab_name": item.get("lab_name"),
            "lab_code": item.get("lab_code"),
            "product": item.get("product"),
            "clause": item.get("clause"),
            "testing_charge": item.get("testing_charge"),
            "qco_document_id": None,
            "relationship": None,
            "order_number": None,
            "order_date": None,
            "scheme": None,
            "mandatory_qco": None,
            "status": None,
            "document_url": None,
            "source_url": item.get("scope_url"),
            "distance": None,
            "effective_date": item.get("effective_date"),
            "remark": item.get("remark"),
            "designation": item.get("designation")
        })

    return normalized

@app.post("/api/search")
def search(
    request: SearchRequest,
    current_user=Depends(get_optional_current_user)
):

    # --------------------------------------------------------
    # Supported languages
    # --------------------------------------------------------

    supported_languages = {
        "en",
        "te",
        "hi"
    }

    if (
        request.language is not None
        and request.language not in supported_languages
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Unsupported language. "
                "Supported languages are: en, te, hi"
            ),
        )


    # --------------------------------------------------------
    # Detect language
    # --------------------------------------------------------

    detected_language = detect_language(request.query)

    language = (
        request.language
        or detected_language["language"]
    )


    # --------------------------------------------------------
    # Response language information
    # --------------------------------------------------------

    response_language = {
        "language": language,
        "language_name": {
            "en": "English",
            "hi": "Hindi",
            "te": "Telugu",
        }[language],
    }


    # --------------------------------------------------------
    # Scope check
    # --------------------------------------------------------

    if not is_bis_related(request.query):

        scope_response = get_scope_response(language)

        return {
            "query": request.query,
            "answer": scope_response["answer"],
            "standards": [],
            "knowledge": [],
            "tests": [],
            "laboratories": [],
            "qcos": [],
            "sources": [],
            "in_scope": False,
            **response_language
        }


    # --------------------------------------------------------
    # RAG RETRIEVAL
    # --------------------------------------------------------

    retrieval_query = prepare_retrieval_query(
        request.query,
        language
    )

    if hybrid_retriever is None:
        raise HTTPException(
            status_code=503,
            detail="BIS retrieval is unavailable because the retriever failed to initialize.",
        )

    try:
        hybrid_results = hybrid_retriever.search(
            retrieval_query,
            semantic_limit=request.limit,
            lab_limit=20
        )
    except Exception as exc:
        print(f"BIS retrieval error: {type(exc).__name__}: {exc}")
        raise HTTPException(
            status_code=503,
            detail=(
                "BIS semantic retrieval is temporarily unavailable. "
                "Please try again shortly."
            ),
        ) from exc

    results = normalize_hybrid_results(hybrid_results)


    # --------------------------------------------------------
    # GROQ GENERATION
    # --------------------------------------------------------

    generated = generate_answer(
        query=request.query,
        retrieved_results=hybrid_results,
        language=language
    )


    # --------------------------------------------------------
    # FINAL RESPONSE
    # --------------------------------------------------------

    retrieved_standards = list(hybrid_results.get("exact_standards", []))
    seen_std = {s.get("standard_number") for s in retrieved_standards if s.get("standard_number")}
    for item in hybrid_results.get("semantic", []):
        num = item.get("standard_number")
        if num and num not in seen_std:
            seen_std.add(num)
            retrieved_standards.append(item)

    response = {
        "query": request.query,
        "answer": generated.get("answer", ""),
        "title": generated.get("title"),
        "summary": generated.get("summary"),
        "sections": generated.get("sections", []),
        "standards": retrieved_standards,
        "knowledge": hybrid_results.get("knowledge", hybrid_results.get("semantic", [])),
        "tests": hybrid_results.get("tests", []),
        "laboratories": hybrid_results.get("laboratories", hybrid_results.get("labs", [])),
        "qcos": hybrid_results.get("qcos", hybrid_results.get("qco", [])),
        "sources": generated.get("sources", []),
        "followups": generated.get("followups", []),
        "evidence_status": generated.get("evidence_status", "supported" if generated.get("sources") else "insufficient"),
        "structured_status": hybrid_results.get("structured_status", "not_found"),
        "structured_error": hybrid_results.get("structured_error"),
        "qco_status": hybrid_results.get("qco_status", "not_found"),
        "qco_error": hybrid_results.get("qco_error"),
        "in_scope": True,
        **response_language
    }


    # --------------------------------------------------------
    # SAVE SEARCH HISTORY
    # --------------------------------------------------------

    if current_user and db:
        cited_standards = []
        for s in hybrid_results.get("standards", []) + hybrid_results.get("exact_standards", []):
            num = s.get("standard_number") or s.get("is_number")
            if num and num not in cited_standards:
                cited_standards.append(num)
        for s in generated.get("sources", []):
            num = s.get("standard_number") or s.get("identifier")
            if num and num not in cited_standards:
                cited_standards.append(num)

        db.collection("search_history").document().set({
            "user_id": current_user["uid"],
            "query": request.query,
            "answer": generated.get("answer", ""),
            "cited_standards": cited_standards,
            "evidence_status": response.get("evidence_status", "supported"),
            "language": language,
            "sources": [
                source.get("standard_number")
                or source.get("id")
                for source in generated.get("sources", [])
            ],
            "created_at": SERVER_TIMESTAMP,
        })


    return response


# ============================================================
# STANDARDS & DISCOVERY ENDPOINTS
# ============================================================

def parse_standard_chunk(doc_id: str, data: dict):
    metadata = data.get("metadata") or {}
    if not isinstance(metadata, dict):
        metadata = {}
    text = data.get("text") or ""

    std_num = data.get("standard_number") or metadata.get("standard_number")
    if not std_num:
        m_is = re.search(r"Indian Standard:\s*(.+?)\s+Title:", text, re.IGNORECASE)
        if not m_is:
            m_is = re.search(r"Indian Standard:\s*([^T\n]+?)(?=\s+Title:|$)", text, re.IGNORECASE)
        if m_is:
            std_num = m_is.group(1).strip()

    title = data.get("title") or metadata.get("title")
    if not title:
        m_t = re.search(r"Title:\s*(.+?)\s+Department:", text, re.IGNORECASE)
        if not m_t:
            m_t = re.search(r"Title:\s*(.*?)(?=\s+(?:Department|Sectional|Type|Published|Standard Name):|$)", text, re.IGNORECASE)
        if m_t:
            title = m_t.group(1).strip()

    dept = data.get("department") or metadata.get("department")
    if not dept:
        m_d = re.search(r"Department:\s*(.+?)\s+Sectional Committee:", text, re.IGNORECASE)
        if not m_d:
            m_d = re.search(r"Department:\s*(.*?)(?=\s+(?:Sectional|Type|Published|Standard Name):|$)", text, re.IGNORECASE)
        if m_d:
            dept = m_d.group(1).strip()

    sec = data.get("sectional_committee") or metadata.get("sectional_committee")
    if not sec:
        m_s = re.search(r"Sectional Committee:\s*(.+?)\s+Type:", text, re.IGNORECASE)
        if not m_s:
            m_s = re.search(r"Sectional Committee:\s*(.*?)(?=\s+(?:Type|Published|Standard Name):|$)", text, re.IGNORECASE)
        if m_s:
            sec = m_s.group(1).strip()

    pub = data.get("published_on") or metadata.get("published_on") or data.get("year") or metadata.get("year")
    if not pub:
        m_p = re.search(r"Published On:\s*([0-9\-]+)", text, re.IGNORECASE)
        if not m_p:
            m_p = re.search(r"Published On:\s*(.*?)(?=\s+(?:Standard Name|Type):|$)", text, re.IGNORECASE)
        if m_p:
            pub = m_p.group(1).strip()

    year = ""
    if pub:
        m_y = re.search(r"\b(19\d\d|20\d\d)\b", str(pub))
        if m_y:
            year = m_y.group(1)

    qco_status = "Voluntary Standard"
    if hybrid_retriever and std_num:
        for k in hybrid_retriever._identifier_keys(std_num):
            if k in hybrid_retriever.qco_by_number:
                qco_status = "Mandatory QCO"
                break

    return {
        "id": doc_id,
        "chunk_id": data.get("chunk_id") or doc_id,
        "document_id": data.get("document_id") or doc_id,
        "standard_number": std_num or "BIS Standard",
        "number": std_num or "BIS Standard",
        "title": title or "Indian Standard Specification",
        "department": dept or "General Engineering",
        "category": dept or "General Engineering",
        "sectional_committee": sec or "",
        "published_on": pub or "",
        "year": year or "Current",
        "status": "Current",
        "qco_status": qco_status,
        "text": text,
        "source": "BIS Firestore Knowledge Base",
    }


@app.get("/api/standards")
def get_standards(
    query: str | None = None,
    department: str | None = None,
    limit: int = 24,
    offset: int = 0
):
    if db is None:
        return {"standards": [], "total": 0}

    results = []
    seen = set()

    if query and query.strip():
        q = query.strip()
        from app.hybrid_retrieval import extract_is_numbers
        is_nums = extract_is_numbers(q)
        if is_nums and hybrid_retriever:
            exact = hybrid_retriever.exact_standards(is_nums)
            for item in exact:
                num = item.get("standard_number") or item.get("title")
                if num and num not in seen:
                    seen.add(num)
                    results.append(item)
        if hybrid_retriever and len(results) < limit:
            sem = hybrid_retriever.semantic_search(q, limit=limit)
            for item in sem:
                num = item.get("standard_number") or item.get("title")
                if num and num not in seen:
                    seen.add(num)
                    results.append(item)
    else:
        stream_limit = min(limit + offset, 50)
        docs = db.collection("standard_chunks_local").limit(stream_limit).stream()
        for doc in docs:
            data = doc.to_dict() or {}
            parsed = parse_standard_chunk(doc.id, data)
            if department and department.lower() not in (parsed.get("department") or "").lower():
                continue
            num = parsed.get("standard_number") or parsed.get("title")
            if num and num not in seen:
                seen.add(num)
                results.append(parsed)

    return {
        "standards": results[offset:offset + limit],
        "total": len(results)
    }


@app.get("/api/standards/{standard_id}")
def get_standard_detail(standard_id: str):
    if db is None:
        raise HTTPException(status_code=503, detail="Database unavailable")

    doc = db.collection("standard_chunks_local").document(standard_id).get()
    if doc.exists:
        return parse_standard_chunk(doc.id, doc.to_dict() or {})

    if hybrid_retriever:
        exact = hybrid_retriever.exact_standards([standard_id])
        if exact:
            return exact[0]

    raise HTTPException(status_code=404, detail="Standard not found")


@app.get("/api/discovery")
def get_discovery(
    query: str | None = None,
    q: str | None = None,
    industry: str | None = None,
    department: str | None = None,
    limit: int = 24
):
    search_term = query or q
    return get_standards(query=search_term, department=department or industry, limit=limit)


# ============================================================
# ANSWER FEEDBACK
# ============================================================

class AnswerFeedbackRequest(BaseModel):
    query: str
    answer: str | None = ""
    rating: str  # "helpful" | "not_helpful"
    comment: str | None = ""
    sources: list[str] | None = None


@app.post("/api/feedback/answer")
def submit_answer_feedback(
    payload: AnswerFeedbackRequest,
    current_user=Depends(get_optional_current_user)
):
    if db is None:
        raise HTTPException(status_code=503, detail="Database unavailable")

    ref = db.collection("feedback").document()
    uid = current_user["uid"] if current_user else "anonymous"
    ref.set({
        "type": "answer_feedback",
        "user_id": uid,
        "query": payload.query,
        "answer_snippet": (payload.answer or "")[:500],
        "rating": payload.rating,
        "comment": (payload.comment or "").strip(),
        "sources": payload.sources or [],
        "created_at": SERVER_TIMESTAMP
    })
    return {"status": "success", "id": ref.id}


# ============================================================
# AUTHENTICATED USER ENDPOINT
# ============================================================

@app.get("/api/auth/me")
def get_me(
    current_user=Depends(get_current_user)
):

    return {
        "uid": current_user["uid"],
        "email": current_user.get("email")
    }