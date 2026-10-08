import re
from google.cloud.firestore_v1.base_vector_query import DistanceMeasure
from google.cloud.firestore_v1.vector import Vector

from app.firebase import db
from app.embedding_runtime import load_embedding_model


FIRESTORE_COLLECTION = "standard_chunks_local"
FIRESTORE_VECTOR_FIELD = "embedding"


def generate_query_embedding(query: str):
    """Generate a 384-dimensional embedding for a user query."""
    embedder = load_embedding_model()
    return embedder.encode(query)


def search_standards(query: str, limit: int = 10):
    """Find the most semantically similar BIS standards from standard_chunks_local in Firestore."""

    if db is None:
        return []

    query_embedding = generate_query_embedding(query)

    vector_query = (
        db.collection(FIRESTORE_COLLECTION)
        .find_nearest(
            vector_field=FIRESTORE_VECTOR_FIELD,
            query_vector=Vector(query_embedding),
            distance_measure=DistanceMeasure.COSINE,
            limit=limit,
            distance_result_field="vector_distance"
        )
    )

    results = vector_query.stream()

    matches = []

    for document in results:
        data = document.to_dict() or {}
        metadata = data.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}
        text = data.get("text") or ""

        standard_number = data.get("standard_number") or metadata.get("standard_number")
        title = data.get("title") or metadata.get("title")
        department = data.get("department") or metadata.get("department")
        sectional_committee = data.get("sectional_committee") or metadata.get("sectional_committee")
        published_on = data.get("published_on") or metadata.get("published_on") or data.get("year") or metadata.get("year")

        if not standard_number:
            m_is = re.search(r"Indian Standard:\s*(.+?)\s+Title:", text, re.IGNORECASE)
            if not m_is:
                m_is = re.search(r"Indian Standard:\s*([^T\n]+?)(?=\s+Title:|$)", text, re.IGNORECASE)
            if m_is:
                standard_number = m_is.group(1).strip()

        if not title:
            m_title = re.search(r"Title:\s*(.+?)\s+Department:", text, re.IGNORECASE)
            if not m_title:
                m_title = re.search(r"Title:\s*(.*?)(?=\s+(?:Department|Sectional|Type|Published|Standard Name):|$)", text, re.IGNORECASE)
            if m_title:
                title = m_title.group(1).strip()

        if not department:
            m_dept = re.search(r"Department:\s*(.+?)\s+Sectional Committee:", text, re.IGNORECASE)
            if not m_dept:
                m_dept = re.search(r"Department:\s*(.*?)(?=\s+(?:Sectional|Type|Published|Standard Name):|$)", text, re.IGNORECASE)
            if m_dept:
                department = m_dept.group(1).strip()

        if not sectional_committee:
            m_sec = re.search(r"Sectional Committee:\s*(.+?)\s+Type:", text, re.IGNORECASE)
            if not m_sec:
                m_sec = re.search(r"Sectional Committee:\s*(.*?)(?=\s+(?:Type|Published|Standard Name):|$)", text, re.IGNORECASE)
            if m_sec:
                sectional_committee = m_sec.group(1).strip()

        if not published_on:
            m_pub = re.search(r"Published On:\s*([0-9\-]+)", text, re.IGNORECASE)
            if not m_pub:
                m_pub = re.search(r"Published On:\s*(.*?)(?=\s+(?:Standard Name|Type):|$)", text, re.IGNORECASE)
            if m_pub:
                published_on = m_pub.group(1).strip()

        matches.append({
            "id": document.id,
            "chunk_id": data.get("chunk_id") or document.id,
            "document_id": data.get("document_id"),
            "standard_id": data.get("document_id"),
            "standard_number": standard_number,
            "part": data.get("part") or metadata.get("part"),
            "section": data.get("section") or metadata.get("section"),
            "year": published_on,
            "published_on": published_on,
            "title": title,
            "department": department,
            "sectional_committee": sectional_committee,
            "product_category": data.get("product_category") or metadata.get("product_category"),
            "industry": data.get("industry") or metadata.get("industry"),
            "scheme": data.get("scheme") or metadata.get("scheme"),
            "mandatory_qco": data.get("mandatory_qco") or metadata.get("mandatory_qco"),
            "status": data.get("status") or metadata.get("status"),
            "text": text,
            "source_url": data.get("source_url") or metadata.get("source_url"),
            "document_url": data.get("document_url") or metadata.get("document_url"),
            "distance": data.get("vector_distance")
        })

    return matches