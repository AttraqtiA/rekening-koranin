# AGENTS.md

# Bank Statement Extractor Web Platform

## Project Overview

This repository is NOT the research project itself.

The research phase has already been completed and published.

The machine learning models already exist and have been trained.

Specifically:

Stage 1:
YOLOv12 Table Detector

Stage 2:
YOLOv12 Structure Detector (Row + Column)

OCR:
PaddleOCR

The purpose of this repository is to build the PRODUCTION WEB APPLICATION that deploys and serves the trained models described in the research paper.

The final product should function similarly to commercial services such as rekeningkoran.com, but powered by the custom YOLOv12 + PaddleOCR pipeline developed in this research.

---

# Product Vision

A user uploads:

* PDF bank statement
* JPG bank statement
* PNG bank statement

The platform automatically:

1. Converts PDFs into page images
2. Detects tables
3. Detects rows and columns
4. Reconstructs table cells
5. Performs OCR
6. Builds structured transaction tables
7. Generates downloadable CSV/XLSX outputs

The user should never see the internal AI pipeline.

The experience should feel like:

Upload → Process → Download

---

# Existing AI Models

The models are already trained.

Do NOT create new training pipelines unless explicitly requested.

Do NOT generate notebook training code.

Do NOT redesign the ML architecture.

Assume these files already exist:

models/
├── stage1_table_detector.pt
├── stage2_structure_detector.pt

Inference only.

The primary objective is deploying and serving these models reliably.

---

# System Architecture

Frontend:
Next.js

Backend:
FastAPI

Database:
PostgreSQL

Queue:
Redis + Celery

Storage:
Local filesystem initially

Deployment:
Ubuntu VPS

Reverse Proxy:
Nginx

Containerization:
Docker + Docker Compose

---

# High-Level Workflow

User Upload
↓
FastAPI receives document
↓
Store original file
↓
Create processing job
↓
Queue background worker
↓
PDF → Images
↓
Stage 1 YOLOv12
(Table Detection)
↓
Stage 2 YOLOv12
(Row + Column Detection)
↓
Cell Reconstruction
↓
PaddleOCR
↓
Data Cleaning
↓
CSV/XLSX Generation
↓
Store Export
↓
Notify User
↓
Download Result

---

# Non-Functional Requirements

Priority Order:

1. Extraction Accuracy
2. Reliability
3. Security
4. Maintainability
5. Performance

Accuracy is more important than maximum throughput.

---

# Security Requirements

Bank statements contain sensitive financial information.

Requirements:

* HTTPS everywhere
* No model training on user data
* No data sharing
* No third-party OCR APIs
* All processing performed locally on VPS
* User uploads isolated per job
* Automatic cleanup of temporary files

Never send bank statement content to external services.

---

# Expected Users

Target users include:

* Accountants
* Auditors
* Bookkeepers
* SMEs
* Financial analysts
* Bank customers

The interface should be designed for non-technical users.

---

# Output Formats

Required:

* CSV
* XLSX

Future:

* JSON API
* QuickBooks export
* Accurate export
* Xero export

---

# Future SaaS Features

Design architecture so future features can be added without major refactoring:

* User accounts
* Payment system
* Subscription plans
* Job history
* Bulk uploads
* API access
* Team workspaces
* Admin dashboard
* Analytics
* Multi-bank optimization

The system should evolve from a thesis project into a commercial-grade Document AI platform.

---

# Important Rule

Whenever making implementation decisions:

Prefer production-ready solutions over research-oriented solutions.

This repository is a deployment platform for an existing AI pipeline, not an experimentation environment.
