# ATLAS Project

## Overview
ATLAS: Analysis and Testing of Language Models for Archival Systems is a test harness for the evaluation of Large Language Model (LLM) Retrieval Augmented Generation (RAG) for Humanities & Social Science (HASS) research. ATLAS is a deliverable of the [AI as Infrastructure (AIINFRA)](https://aiinfra.anu.edu.au) project. AIINFRA's primary goal is to develop an evaluation framework for LLM RAG systems designed for historical research. 

## Major Releases
All versions: https://doi.org/10.5281/zenodo.17204351. Cite the version DOI for the release you ran.

v0.5.0: https://github.com/AI-as-Infrastructure/aiinfra-atlas/releases/tag/v0.5.0 | https://doi.org/10.5281/zenodo.25029377.

v0.4.0: https://github.com/AI-as-Infrastructure/aiinfra-atlas/releases/tag/v0.4.0 | https://doi.org/10.5281/zenodo.23783223.

v0.3.0: https://github.com/AI-as-Infrastructure/aiinfra-atlas/releases/tag/v0.3.0 | https://doi.org/10.5281/zenodo.20174214.

v0.2.0: https://github.com/AI-as-Infrastructure/aiinfra-atlas/releases/tag/v0.2.0 | https://doi.org/10.5281/zenodo.17204370.

## Project Status
The project is under active development and makes heavy use of AI coding support. The tool supports authenticated access (AWS Cognito), implements hybrid search (BM25 + dense via RRF), and has been exercised in load‑testing scenarios up to ~30 concurrent users. The default backend corpus (1901 Hansard from Australia, United Kingdom, Aotearoa / New Zealand) can be swapped out.

## Environment Requirements

- **Python:** 3.10 (required for backend and all scripts)
- **Node.js:** 22.14.0 (required for frontend; enforced via .nvmrc and package.json)
- **requirements.lock** is used at build time. It pins the production environment (Linux, CPU PyTorch). Regenerate with ```make l``` only if your system needs different builds.
- **frontend/package-lock.json** is tracked; deploy scripts install with `npm ci`.


## Core Components
ATLAS is built using the following technologies:

- FastAPI
- Vue 3
- Vite
- Chroma DB
- LangChain
- OpenTelemetry
- Phoenix (self-hosted, open-source Arize Phoenix) 

Other dependencies include: Python virtual environments (`venv`), NVM, Sentence Transformers for embeddings, `rank-bm25` for BM25 lexical search (hybrid mode), and optional LLM providers (OpenAI, Anthropic, Ollama, etc.).

## Quick Start

1. Clone the repository.
2. Install Git LFS and pull the default vector store:
   ```bash
   git lfs install
   git lfs pull
   ```
3. Rename .env.template to .env.development and update the settings.
4. Start the development server (dependencies will be installed automatically):

   ```bash
   # Terminal 1 - Backend (FastAPI + ChromaDB)
   make b

   # Terminal 2 - Frontend (Vue + Vite)
   make f
   ```
5. Access the frontend via http://localhost:5173
6. (Optional) To clean and reset your environment:
   ```bash
   make d
   ```

## Command Reference

ATLAS uses a simplified command structure for common operations. Here are the main commands:

### Development
- `make b` - Start backend development server
- `make f` - Start frontend development server
- `make d` - Destroy development environment

### Deployment
- `make p` - Deploy to production
- `make dp` - Delete production environment
- `make s` - Deploy to local staging environment
- `make ds` - Delete local staging environment
- `make cf` - Deploy behind Cloudflare Zero Trust Tunnel
- `make scf` - Stop Cloudflare tunnel deployment gracefully
- `make dcf` - Delete Cloudflare tunnel deployment

### Utilities
- `make l` - Generate requirements.lock
- `make c` - Check Python environment
- `make vs` - Create vector store (shared app venv)
- `make vs-cpu` - Create vector store (isolated CPU venv)
- `make vs-gpu` - Create vector store (isolated GPU venv; defaults to CUDA 12.8 for RTX 50‑series)
- `make r` - Generate retriever
- `make xs` - Create XML vector store

### Analysis and Monitoring
- `make backup-prod` - Backup Phoenix telemetry data from production
- `make hansard-analysis` - Run Hansard parliamentary data analysis with visualizations

### Inter-rater Reliability Study
- `make seed` - Seed inter-rater sessions from `data/seed_questions.json` (backend must be running on localhost:8000)
- `make seed-dry` - Validate the seed JSON and print the sizing check without submitting
- `make seed-reset` - Delete the configured `INTER_RATER_PROJECT` from Phoenix to return to baseline (refuses prod-looking names without `--force`)

See [Inter-rater Ratings](docs/inter_rater.md) for the full focus-group workflow, canonical configuration, and the researcher checklist.

For detailed help on any command, use:
```bash
make help-<command>
# Example: make help-b
```

To see all available commands:
```bash
make help
```

### Default Vector Store Setup

ATLAS requires a vector store for semantic search. You have two options:

1. **Use Mean Pooling (Default)**
   - No additional setup required
   - Uses a simple but effective embedding strategy
   - Suitable for basic testing and development

2. **Generate Custom Vector Store**
   - Recommended for production use
   - Provides better semantic search capabilities
   - Run the following command:
   ```bash
   make vs          # shared app venv
   # or
   make vs-cpu      # isolated CPU venv
   make vs-gpu      # isolated GPU venv (defaults to CUDA 12.8 / RTX 50‑series)
   ```
   This will:
   - Generate embeddings using the BERT model
   - Create a vector store in `backend/targets/chroma_db/`
   - May take several minutes depending on your system

Note: The vector store generation process is optional but recommended for optimal performance. The default vector store included in the repository has been pre-generated using the create store process and includes fine-tuned embeddings. However, to use these fine-tuned embeddings, you'll need the corresponding fine-tuned model files in your models directory. If you don't have these files, the system will fall back to using mean pooling for embeddings.

### Vector Store & Retriever Generation Workflow

ATLAS provides a workflow for building new vector stores and generating compatible retrievers:

- The `create/` directory contains template scripts for generating vector stores (e.g., Hansard) and matching retriever classes.
- You can add new corpora (e.g., novels, newspapers) by copying and adapting these scripts.
- The following Makefile targets are available:

```bash
make vs      # Builds the vector store using create/create_hansard_store.py
make r       # Generates a compatible retriever using create/create_hansard_retriever.py
```

Both targets will:
- Ensure the Python virtual environment is set up and dependencies are installed
- Use the unified project requirements.txt for consistency
- Output results to the `create/output/` directory

This workflow ensures that your retrievers are always in sync with your vector store schema and configuration. 

## Additional Documentation

### Architecture and Configuration
- [Analysis](docs/analysis.md) - Phoenix backup data analysis for user feedback and system performance
- [Authentication](docs/authentication.md) - AWS Cognito setup and configuration
- [Backups](docs/backups.md) - Phoenix telemetry data backup configuration and automation
- [Configuration Guide](docs/configuration.md) - Environment files, API keys, and system configuration
- [Data Privacy](docs/data_privacy.md) - Anonymity, telemetry, and PII avoidance
- [GPU Compatibility](docs/gpu_compatibility.md) - Optional NVIDIA GPU setup for performance enhancement (RTX 5090/50‑series default with CUDA 12.8, guidance for other GPUs)
- [Test Targets](docs/test_targets.md) - LLM configurations, vector store integration, and target management
- [Key Modules](docs/key_modules.md) - Core backend modules and their responsibilities
- [Vector Store Manifest](docs/manifest.md) - Corpus‑agnostic schema, generation, and usage

### Development and Deployment
- [Development Environment](docs/development.md) - Local development setup, workflow, and debugging
- [Testing](docs/testing.md) - Test suite, running tests, and writing new tests
- [Staging Environment](docs/staging.md) - Local staging deployment for development and testing
- [Production Deployment](docs/production.md) - Complete production deployment guide with SSL, systemd services, and maintenance
- [Cloudflare Tunnel Deployment](docs/cloudflare.md) - Deploy behind Cloudflare Zero Trust with no exposed ports
- [Health Monitoring](docs/health_monitoring.md) - System health checks, monitoring, and troubleshooting
- [Load Testing Framework](docs/load_testing.md) - Performance testing and optimization guidelines
- [Vector Store Creation](docs/create_store.md) - Building and managing vector stores and retrievers

### User Interface and Features
- [FAQ](frontend/src/pages/FAQPage.vue) - Frequently asked questions and system limitations
- [Inter-rater Ratings](docs/inter_rater.md) - End-to-end flow, configuration, privacy

## License
- [License](LICENSE.md)