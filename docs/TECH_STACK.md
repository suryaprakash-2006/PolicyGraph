# Technology Stack

The following is the team's selected planned stack for PolicyGraph Sentinel. Specific versions and service configurations will be pinned during implementation.

| Category | Technologies | Responsibility |
|---|---|---|
| Frontend | React.js, TypeScript, Vite | Interactive analyst dashboard |
| UI & Visualization | Tailwind CSS, React Flow, Recharts | UI styling, reasoning graph and comparison charts |
| Backend | Python, FastAPI | APIs and application logic |
| PDF Processing | PyMuPDF, pdfplumber | Text, table and page extraction |
| OCR | Tesseract OCR | Text extraction from scanned policy documents |
| LLM | Groq API | AI-assisted policy understanding and structured extraction |
| NLP & Embeddings | Sentence Transformers | Semantic matching and policy comparison |
| Medical Entity Extraction | spaCy, medical terminology/code dictionaries | Medical terms, procedures and diagnosis-code references |
| Rule Engine | Python, Pydantic | Structured policy rules and deterministic evaluation |
| Knowledge Graph | Neo4j | Relationships among clinical conditions, coverage and payment rules |
| Database | PostgreSQL | Structured policy data and comparison results |
| Vector Index | FAISS | Semantic embedding index and passage retrieval |
| Document Storage | Local file storage / cloud object storage | Original PDFs and processed documents |
| Background Processing | Celery, Redis | Asynchronous document-processing tasks |
| Version Control | Git, GitHub | Source management and collaboration |
| Testing | Pytest, Vitest | Backend and frontend testing |

## Separation of responsibilities

- PostgreSQL: canonical structured records and application data.
- Neo4j: connected policy entities and relationships.
- FAISS: semantic retrieval index; retrieved text must be verified against original sources.
- Document storage: original source files and derived parsing outputs.

This file describes the intended stack, not completed integrations.
