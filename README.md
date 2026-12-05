# StandIQ

**AI-Powered Bureau of Indian Standards (BIS) Compliance & Standards Intelligence Assistant**

---

## 1. Project Overview

**StandIQ** is an AI-powered regulatory intelligence and compliance assistant built for the Bureau of Indian Standards (BIS) ecosystem. It enables manufacturers, MSMEs, importers, testing laboratories, and compliance professionals to search Indian Standards (IS), Quality Control Orders (QCOs), BIS certification schemes, and LIMS-recognized testing laboratories using natural language—with grounded citations, multilingual support, and integrated consultant workflows.

---

## 2. Problem Statement

Navigating BIS compliance in India requires cross-referencing fragmented, domain-heavy regulatory resources:
- Thousands of Indian Standards (IS codes) across diverse product categories.
- Mandatory Quality Control Orders (QCOs) issued by ministries with varying enforcement timelines.
- BIS-recognized Laboratory Information Management System (LIMS) testing facilities and test scopes.
- Complex certification pathways (ISI Mark, CRS, Hallmarking, Foreign Manufacturers Certification Scheme).

For MSMEs, startups, and compliance teams, manually locating applicable standards, identifying accredited labs, and understanding certification requirements is slow, error-prone, and often requires costly intermediary research.

---

## 3. Proposed Solution

StandIQ unifies BIS standards, QCOs, certification guidelines, and LIMS testing laboratory records into a **hybrid Retrieval-Augmented Generation (RAG)** platform:
- Combines **structured identifier & keyword lookup** with **dense semantic vector search** (ONNX-accelerated Sentence Transformer embeddings).
- Grounds every answer in retrieved BIS records via **Groq LLM inference** so responses cite actual IS numbers, QCO references, and lab details rather than hallucinating regulations.
- Provides a **marketplace & consultation workflow** backed by Firebase Authentication and Cloud Firestore, allowing users to connect with verified BIS compliance consultants when expert assistance is needed.

---

## 4. Key Features

- **Natural Language BIS Search & Q&A**: Ask compliance questions in plain language (e.g., *"Which IS standard and accredited labs apply to LED luminaires?"*) and receive structured, citation-backed answers.
- **Hybrid Retrieval Engine**: Combines exact IS/QCO/LIMS identifier matching, structured lookup indexes, and semantic vector similarity search.
- **Multilingual Query & Response Support**: Detects query language and prepares retrieval queries while generating responses in the user's preferred language.
- **Scope Guardrails**: Automatically filters out-of-scope queries so the assistant stays focused on BIS compliance, standards, QCOs, certification, and testing.
- **Standards & Discovery Explorer**: Browse and inspect BIS standards, QCO relationships, and testing laboratory capabilities via dedicated API endpoints.
- **Consultant Marketplace & Live Chat**: Role-based workflows (users, consultants, admins) with consultation requests, status lifecycle management, session-based chat, and feedback/ratings.
- **Search History & Answer Feedback**: Authenticated users can review past searches and submit answer quality feedback.

---

## 5. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, Vite 8, React Router 7, Framer Motion, React Markdown (`remark-gfm`), Firebase Web SDK |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic, `python-dotenv` |
| **AI & Retrieval** | Groq API (`qwen/qwen3.8-27b`), Sentence Transformers / ONNX Runtime (`onnxruntime`), Hybrid Semantic + Structured Lookup |
| **Database & Auth** | Google Cloud Firestore, Firebase Admin SDK, Firebase Authentication |
| **Deployment** | Vercel (Frontend), Render (Backend) |

---

## 6. System Architecture

```text
+-------------------------------------------------------------------+
|                        Frontend (React + Vite)                    |
|  - Search & Compliance Assistant UI                               |
|  - Standards Discovery, Consultant Marketplace, Chat, History     |
|  - Firebase Auth (Client SDK)                                     |
+---------------------------------+---------------------------------+
                                  | HTTPS / REST JSON + Bearer Token
                                  v
+-------------------------------------------------------------------+
|                      Backend (FastAPI + Uvicorn)                  |
|  - Auth Middleware (Firebase ID Token Verification)               |
|  - Scope & Language Detection                                     |
|  - Hybrid Retriever (Structured Index + Semantic Vector Search)   |
|  - Grounded Answer Generation (Groq LLM)                          |
|  - Routers: /api/search, /api/standards, /api/consultancies,      |
|             /api/consultations, /api/chat, /api/feedback, /admin  |
+----------------+---------------------------------+----------------+
                 |                                 |
                 v                                 v
+---------------------------------+ +-------------------------------+
|   Local / Vector Knowledge      | |    Firebase / Cloud Firestore |
|   - Structured BIS/QCO/LIMS     | |    - Users & Consultants      |
|     JSON Indexes                | |    - Consultations & Chat     |
|   - ONNX Embedding Runtime      | |    - Search History &         |
|   - Vector Embeddings           | |      Feedback                 |
+---------------------------------+ +-------------------------------+
```

### Repository Structure

```text
StandIQ/
├── frontend/                  # React + Vite web application
│   ├── public/                # Static assets
│   ├── src/                   # Components, pages, routing, Firebase client
│   ├── package.json           # Frontend dependencies & scripts
│   ├── package-lock.json      # Locked dependency tree
│   ├── vercel.json            # Vercel SPA rewrite configuration
│   └── .env.example           # Frontend environment variable template
│
├── backend/                   # FastAPI backend & RAG pipeline
│   ├── app/                   # Core API, retrieval, generation, auth, routes
│   │   ├── auth/              # Firebase token verification & role dependencies
│   │   ├── routes/            # Consultancies, consultations, chat, feedback, history, admin
│   │   ├── services/          # Business logic services
│   │   ├── main.py            # FastAPI entrypoint & core endpoints
│   │   ├── hybrid_retrieval.py# Hybrid semantic + structured retrieval engine
│   │   ├── structured_lookup.py# Exact IS/QCO/LIMS structured index
│   │   ├── embedding_runtime.py# ONNX embedding inference runtime
│   │   ├── generation.py      # Groq LLM grounded response generation
│   │   ├── firebase.py        # Firebase Admin & Firestore initialization
│   │   ├── language.py        # Language detection & query normalization
│   │   └── scope.py           # BIS domain scope classification
│   ├── data/                  # Curated manifests, lineage, and normalized datasets
│   ├── ingestion/             # Data ingestion pipelines
│   ├── scripts/               # Embedding, upload, and evaluation scripts
│   ├── requirements.txt       # Runtime Python dependencies
│   ├── requirements-build.txt # Offline embedding / ONNX build dependencies
│   └── .env.example           # Backend environment variable template
│
├── render.yaml                # Render deployment blueprint for backend API
├── .gitignore                 # Excludes secrets, virtualenvs, node_modules, build artifacts
└── README.md                  # Project documentation
```

---

## 7. How RAG and Semantic Search Work

StandIQ uses a multi-stage **Hybrid RAG** pipeline to maximize both precision on regulatory codes and recall on natural-language queries:

1. **Scope & Language Processing**: Incoming queries are checked by `scope.py` to confirm BIS domain relevance and processed by `language.py` to detect the user's language and normalize the retrieval query.
2. **Structured Identifier Lookup (`structured_lookup.py`)**: Extracts official identifiers (such as `IS`, `ISO`, `IEC`, `QCO`, or `LIMS` lab codes) and performs fast deterministic matching against normalized BIS standards, QCO links, and LIMS laboratory records.
3. **Dense Semantic Retrieval (`hybrid_retrieval.py` + `embedding_runtime.py`)**: Encodes the query into dense vector embeddings using an ONNX-optimized Sentence Transformer runtime (`onnxruntime`) and scores semantic similarity against indexed BIS knowledge chunks (with Firestore or local vector search support).
4. **Score Fusion & Context Ranking**: Combines structured matches, keyword signals, and semantic similarity scores to assemble the highest-relevance regulatory context (standards, QCOs, labs, and testing scopes).
5. **Grounded Generation (`generation.py`)**: Feeds the retrieved context and strict grounding instructions into the Groq LLM (`GROQ_MODEL`) to synthesize a clear, structured compliance answer with official references.

---

## 8. Firestore Integration

Cloud Firestore serves as the persistent operational database and optional vector/document store:
- **Authentication & Role Mapping**: Firebase ID tokens issued on the frontend are verified on the backend via `firebase-admin` (`app/auth/`).
- **Compliance & Marketplace Collections**: Stores consultant profiles, consultation requests and lifecycle states (`accept`, `reject`, `start`, `complete`, `cancel`), real-time chat sessions and messages, user search history, and answer/consultant feedback.
- **Credential Flexibility**: `app/firebase.py` supports either a `FIREBASE_SERVICE_ACCOUNT_JSON` environment variable (recommended for cloud deployments like Render) or a local `backend/credentials/firebase-service-account.json` file (git-ignored).

---

## 9. Frontend Setup Instructions

### Prerequisites
- Node.js 18+ and npm

### Steps

```bash
cd frontend
npm install
cp .env.example .env
# Update .env if your backend runs on a different host/port
npm run dev
```

The frontend development server starts at `http://localhost:5173`.

To create a production build:

```bash
npm run build
```

---

## 10. Backend Setup Instructions

### Prerequisites
- Python 3.10+

### Steps

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell)**:
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **macOS / Linux**:
  ```bash
  source .venv/bin/activate
  ```

Install dependencies and configure environment variables:

```bash
pip install -r requirements.txt
cp .env.example .env
# Populate .env with your API keys and Firebase configuration
```

*(Optional)* If running offline embedding generation or model conversion scripts, also install `requirements-build.txt`:

```bash
pip install -r requirements-build.txt
```

Start the FastAPI server:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000` with interactive Swagger docs at `http://localhost:8000/docs`.

---

## 11. Environment Variable Configuration

### Backend (`backend/.env`)

| Variable | Description | Example / Default |
| :--- | :--- | :--- |
| `GROQ_API_KEY` | API key for Groq LLM inference | `your-groq-api-key` |
| `GROQ_MODEL` | Groq model identifier | `qwen/qwen3.8-27b` |
| `GEMINI_API_KEY` | Google Gemini API key (used by ingestion/evaluation tooling) | `your-gemini-api-key` |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Single-line JSON string of Firebase service account credentials | `{"type":"service_account",...}` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed frontend origins | `https://your-app.vercel.app` |
| `LOCAL_VECTOR_SEARCH` | Enable local vector search index | `true` |
| `DISABLE_FIREBASE` | Disable Firebase initialization for offline/local-only testing | `false` |

> **Security Note**: Never commit `.env` files or `firebase-service-account.json` to version control. Use `.env.example` as a template only.

### Frontend (`frontend/.env`)

| Variable | Description | Default |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | Base URL of the FastAPI backend | `http://localhost:8000` |
| `VITE_API_URL` | Alternate API URL variable | `http://localhost:8000` |

---

## 12. API Information

### Core & Discovery Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Service status check |
| `GET` | `/health` | Health check endpoint |
| `GET` | `/firebase-test` | Verifies Firestore connectivity |
| `POST` | `/api/search` | Hybrid RAG compliance search & AI answer generation |
| `GET` | `/api/standards` | List/filter BIS standards |
| `GET` | `/api/standards/{standard_id}` | Retrieve detailed metadata for a specific standard |
| `GET` | `/api/discovery` | Discovery feed for BIS standards and categories |
| `POST` | `/api/feedback/answer` | Submit feedback on an AI-generated answer |
| `GET` | `/api/auth/me` | Return authenticated user profile & role |

### Feature Routers

- **Consultancies** (`/api/consultancies`): Browse, create, update, and manage BIS consultant profiles.
- **Consultations** (`/api/consultations`): Create consultation requests and manage lifecycle actions (`accept`, `reject`, `start`, `complete`, `cancel`).
- **Chat** (`/api/chat`): Create/close consultation chat sessions and exchange messages.
- **Feedback** (`/api/feedback`): Submit and retrieve consultant ratings and reviews.
- **History** (`/api/history`): View and clear user search history.
- **Admin** (`/api/admin`): Administrative endpoints for consultants, consultations, feedback, and platform stats.

---

## 13. Screenshots

> *Screenshots of the StandIQ interface can be added here.*

| View | Preview |
| :--- | :--- |
| **AI Compliance Search & Grounded Answer** | `[Placeholder: Add screenshot of search results with IS/QCO citations]` |
| **Standards & LIMS Lab Discovery** | `[Placeholder: Add screenshot of standards & testing lab explorer]` |
| **Consultant Marketplace & Chat** | `[Placeholder: Add screenshot of consultation booking & chat UI]` |

---

## 14. Future Enhancements

- **Automated BIS Gazette & QCO Sync**: Scheduled ingestion pipeline to automatically track new BIS notifications, amendments, and QCO updates.
- **Document & Test Report Upload Analysis**: Allow manufacturers to upload product specs or BOMs to automatically map applicable IS standards and mandatory tests.
- **Compliance Checklist & Cost Estimator**: Step-by-step BIS certification readiness tracker with estimated testing timelines and fee breakdowns.
- **Expanded Regional Language Support**: Voice and vernacular UI support tailored for MSMEs across India.
