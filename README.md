# Full Agentic IA Project

This project provides a set of agentic Model Context Protocol (MCP) servers packaged via Docker Compose. It serves as a backend ecosystem for agents that need to perform SQL CRUD operations and Semantic Search using vector databases.

## Services Overview

The project spins up the following services via `docker-compose`:

1. **MySQL (`mysql`)**
   - MySQL 8.0 database named `gis_tunisie`.
   - Exposed on port `3306`.
   - Initialization scripts can be placed in `mysql_init/`.

2. **Qdrant (`qdrant`)**
   - Qdrant Vector Database for semantic search operations.
   - Exposed on ports `6333` (REST API) and `6334` (gRPC).

3. **SQL CRUD MCP Server (`mcp-crud-sql`)**
   - Provides tools for reading and writing data to the MySQL database.
   - Serves an MCP Server over Server-Sent Events (SSE) on port `8001`.
   - Accessible at: `http://localhost:8001/sse`

4. **Qdrant Semantic Search MCP Server (`mcp-qdrant-search`)**
   - Provides tools for managing document embeddings and querying the Qdrant database.
   - Utilizes `nomic-embed-text` running locally via Ollama.
   - Serves an MCP Server over SSE on port `8002`.
   - Accessible at: `http://localhost:8002/sse`

## Prerequisites

- **Docker & Docker Compose**: Ensure you have Docker installed and running on your system.
- **Ollama**: Required for local embeddings. You must have Ollama running locally.
  - Pull the required embedding model before starting the project:
    ```bash
    ollama pull nomic-embed-text
    ```

## Setup & Execution

1. **Environment Variables**
   Create a `.env` file in the root directory by copying the provided example template:
   ```bash
   cp .env.example .env
   ```
   *Edit the `.env` file to match your local setup if necessary.*

2. **Start the Services**
   Use Docker Compose to build and start all containers:
   ```bash
   docker-compose up --build -d
   ```

3. **Verify the Services**
   You can check the logs of your services to ensure they started successfully:
   ```bash
   docker-compose logs -f
   ```

## Connecting Agents

Your LLM agents (using LangGraph, LangChain, or direct MCP clients) can connect to the MCP servers via HTTP using the SSE transport protocol:

- **SQL Operations Toolset**: `http://localhost:8001/sse`
- **Semantic Search Toolset**: `http://localhost:8002/sse`
