"""
Service layer for the resume-matcher project.

All vector-database and embedding logic lives here so that Django views can
stay thin. The four pieces are:

- embeddings.py       Wraps SentenceTransformers, returns 384-dim vectors.
- qdrant_service.py   Wraps qdrant-client (collections, upsert, search, delete).
- pdf_parser.py       Uses PyMuPDF to extract clean text from uploaded PDFs.
- matcher.py          Orchestrates: text -> embedding -> Qdrant search -> matches.
- retention.py        TTL purge + global-cap enforcement (no-auth hardening).
"""
