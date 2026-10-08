"""Canonical adapter for BIS Product Certification sources."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urldefrag

import requests
from bs4 import BeautifulSoup


SOURCE_URLS = {
    "overview": (
        "https://www.bis.gov.in/"
        "product-certification/product-certification-overview/?lang=en"
    ),
    "products_compulsory": (
        "https://www.bis.gov.in/"
        "product-certification/"
        "products-under-compulsory-certification/?lang=en"
    ),
    "process": (
        "https://www.bis.gov.in/"
        "product-certification/"
        "product-certification-process/?lang=en"
    ),
    "product_specific": (
        "https://www.bis.gov.in/"
        "product-certification/"
        "product-specific-information-2/?lang=en"
    ),
    "fee": (
        "https://www.bis.gov.in/"
        "product-certification/"
        "product-certification-fee/?lang=en"
    ),
    "faq": (
        "https://www.bis.gov.in/"
        "product-certification/"
        "product-certification-faq/?lang=en"
    ),
    "online_information": (
        "https://www.bis.gov.in/"
        "product-certification/"
        "online-information/?lang=en"
    ),
}


# These terms identify documents that belong to the Product Certification
# knowledge domain. The filter is intentionally conservative.
CERTIFICATION_TERMS = (
    "scheme-i",
    "scheme – i",
    "scheme –i",
    "scheme iv",
    "scheme-iv",
    "scheme – iv",
    "scheme –iv",
    "conformity assessment",
    "grant of licence",
    "grant of license",
    "renewal of licence",
    "renewal of license",
    "change in scope of licence",
    "change in scope of license",
    "non-conformity",
    "non conformity",
    "unsatisfactory performance",
    "retesting",
    "factory surveillance",
    "market surveillance",
    "certificate of conformity",
    "grant of coc",
    "renewal of coc",
    "coc surveillance",
    "product certification",
    "product manual",
    "marking fee",
    "simplified procedure",
    "additional guidelines for scheme",
)


def _clean_text(value: str) -> str:
    """Normalize page text."""

    return " ".join(
        (value or "").split()
    ).strip()


def _is_certification_pdf(
    label: str,
    url: str,
) -> bool:
    """Return True when a PDF is clearly certification-related."""

    haystack = _clean_text(
        f"{label} {url}"
    ).lower()

    return any(
        term in haystack
        for term in CERTIFICATION_TERMS
    )


def _fetch_page(
    session: requests.Session,
    url: str,
) -> dict[str, Any]:
    """Fetch and parse one official BIS page."""

    response = session.get(
        url,
        timeout=60,
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser",
    )

    title = (
        _clean_text(
            soup.title.get_text(
                " ",
                strip=True,
            )
        )
        if soup.title
        else ""
    )

    main = (
        soup.find("main")
        or soup.find("article")
        or soup.body
    )

    text = (
        _clean_text(
            main.get_text(
                " ",
                strip=True,
            )
        )
        if main
        else ""
    )

    links: list[dict[str, str]] = []

    for anchor in soup.find_all(
        "a",
        href=True,
    ):
        label = _clean_text(
            anchor.get_text(
                " ",
                strip=True,
            )
        )

        href = anchor.get(
            "href",
            "",
        ).strip()

        if not href:
            continue

        links.append(
            {
                "label": label,
                "url": href,
            }
        )

    pdf_links = [
        link
        for link in links
        if ".pdf" in link["url"].lower()
    ]

    return {
        "url": url,
        "title": title,
        "text": text,
        "link_count": len(links),
        "pdf_count": len(pdf_links),
        "pdf_links": pdf_links,
    }


def _build_certification_documents(
    pages: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    """Build a deduplicated certification-document registry."""

    documents: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for page_name, page in pages.items():
        for pdf in page.get(
            "pdf_links",
            [],
        ):
            label = pdf.get(
                "label",
                "",
            )

            raw_url = pdf.get(
                "url",
                "",
            )

            if not raw_url:
                continue

            clean_url, _fragment = urldefrag(
                raw_url
            )

            if not _is_certification_pdf(
                label,
                clean_url,
            ):
                continue

            if clean_url in seen_urls:
                continue

            seen_urls.add(clean_url)

            documents.append(
                {
                    "document_id": (
                        "cert-"
                        + str(
                            len(documents) + 1
                        ).zfill(4)
                    ),
                    "title": label,
                    "url": clean_url,
                    "discovered_from": page_name,
                    "source_type": (
                        "BIS_OFFICIAL_CERTIFICATION_DOCUMENT"
                    ),
                }
            )

    return documents


def collect_certification() -> dict[str, Any]:
    """Collect authoritative BIS Product Certification pages."""

    retrieved_at = datetime.now(
        timezone.utc
    ).isoformat()

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0",
            "Accept": (
                "text/html,application/xhtml+xml,"
                "application/xml;q=0.9,*/*;q=0.8"
            ),
        }
    )

    pages: dict[str, dict[str, Any]] = {}
    failures: list[dict[str, str]] = []

    for source_name, url in SOURCE_URLS.items():
        try:
            pages[source_name] = _fetch_page(
                session,
                url,
            )
        except Exception as exc:
            failures.append(
                {
                    "source_name": source_name,
                    "url": url,
                    "error": str(exc),
                }
            )

    certification_documents = (
        _build_certification_documents(
            pages
        )
    )

    total_pdf_links = sum(
        page["pdf_count"]
        for page in pages.values()
    )

    payload = {
        "source": {
            "source_id": "bis_certification",
            "source_name": "BIS Product Certification",
            "retrieved_at": retrieved_at,
        },
        "pages": pages,
        "certification_documents": (
            certification_documents
        ),
        "failures": failures,
        "statistics": {
            "pages_requested": len(
                SOURCE_URLS
            ),
            "pages_collected": len(
                pages
            ),
            "page_failures": len(
                failures
            ),
            "raw_pdf_links_discovered": (
                total_pdf_links
            ),
            "unique_certification_documents": (
                len(certification_documents)
            ),
        },
    }

    return {
        "content": json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
        ),
        "content_type": "application/json",
        "metadata": {
            "source_id": "bis_certification",
            "source_urls": list(
                SOURCE_URLS.values()
            ),
            "pages_collected": len(
                pages
            ),
            "page_failures": len(
                failures
            ),
            "raw_pdf_links_discovered": (
                total_pdf_links
            ),
            "unique_certification_documents": (
                len(certification_documents)
            ),
            "collector": "certification",
        },
        "parser_version": "2.0",
        "schema_version": "1.0",
        "record_count": len(
            pages
        ),
    }