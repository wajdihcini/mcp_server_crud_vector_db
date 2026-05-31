"""
MCP Server — GIS Tunisie CRUD (Gouvernorats)
=============================================
Exposes all CRUD operations on the `gouvernorats` table as MCP tools
so that Claude / any MCP-compatible agent can interact with the database.

Transport : stdio (default) — works with Claude Desktop & local agents.

Run:
    python mcp_server_crud_sql.py
    # or
    mcp run mcp_server_crud_sql.py
"""

import os
from contextlib import contextmanager
from decimal import Decimal
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from sqlalchemy import (
    Column, Integer, String, Numeric, TIMESTAMP,
    create_engine, func, text
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

# ---------------------------------------------------------------------------
# Config — load from .env if present, otherwise fall back to defaults
# ---------------------------------------------------------------------------
load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://root@localhost/gis_tunisie"
)

# ---------------------------------------------------------------------------
# Database setup (inline — no external database.py needed)
# ---------------------------------------------------------------------------
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


@contextmanager
def get_db():
    """Context-manager-based DB session (replaces FastAPI Depends)."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# SQLAlchemy Model (inline — no external models.py needed)
# ---------------------------------------------------------------------------
class Gouvernorat(Base):
    __tablename__ = "gouvernorats"

    id          = Column(Integer, primary_key=True, index=True, autoincrement=True)
    code        = Column(String(10),  nullable=False)
    nom_ar      = Column(String(100), nullable=True)
    nom_fr      = Column(String(100), nullable=False)
    region      = Column(String(50),  nullable=True)
    superficie  = Column(Numeric(10, 2), nullable=True)
    population  = Column(Integer,     nullable=True)
    chef_lieu   = Column(String(100), nullable=True)
    latitude    = Column(Numeric(10, 6), nullable=True)
    longitude   = Column(Numeric(10, 6), nullable=True)
    created_at  = Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False)


# Ensure tables exist on startup (safe — won't overwrite existing data)
Base.metadata.create_all(bind=engine)


# ---------------------------------------------------------------------------
# Helper: convert ORM row → plain dict (handles Decimal & datetime)
# ---------------------------------------------------------------------------
def _row_to_dict(row: Gouvernorat) -> dict:
    return {
        "id":         row.id,
        "code":       row.code,
        "nom_ar":     row.nom_ar,
        "nom_fr":     row.nom_fr,
        "region":     row.region,
        "superficie": float(row.superficie) if row.superficie is not None else None,
        "population": row.population,
        "chef_lieu":  row.chef_lieu,
        "latitude":   float(row.latitude)   if row.latitude   is not None else None,
        "longitude":  float(row.longitude)  if row.longitude  is not None else None,
        "created_at": row.created_at.isoformat() if isinstance(row.created_at, datetime) else str(row.created_at),
    }


# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------
mcp = FastMCP(
    name="GIS Tunisie CRUD",
    instructions=(
        "You have full CRUD access to the `gouvernorats` table of the GIS Tunisie "
        "MySQL database. Use these tools to list, retrieve, create, update, or delete "
        "gouvernorat records, and to query the top-population view."
    ),
)


# ── READ ALL ────────────────────────────────────────────────────────────────
@mcp.tool(
    name="list_gouvernorats",
    description="Return a paginated list of all gouvernorats from the database.",
)
def list_gouvernorats(skip: int = 0, limit: int = 100) -> list[dict]:
    """
    Return a paginated list of all gouvernorats.

    Args:
        skip:  Number of records to skip (default 0).
        limit: Maximum number of records to return (default 100).

    Returns:
        List of gouvernorat objects as dicts.
    """
    with get_db() as db:
        rows = db.query(Gouvernorat).offset(skip).limit(limit).all()
        return [_row_to_dict(r) for r in rows]


# ── READ ONE ────────────────────────────────────────────────────────────────
@mcp.tool(
    name="get_gouvernorat",
    description="Retrieve a single gouvernorat by its integer primary key ID.",
)
def get_gouvernorat(gouvernorat_id: int) -> dict:
    """
    Retrieve a single gouvernorat by its ID.

    Args:
        gouvernorat_id: The integer primary key of the gouvernorat.

    Returns:
        The gouvernorat dict, or an error message if not found.
    """
    with get_db() as db:
        row = db.query(Gouvernorat).filter(Gouvernorat.id == gouvernorat_id).first()
        if row is None:
            return {"error": f"Gouvernorat with id={gouvernorat_id} not found."}
        return _row_to_dict(row)


# ── CREATE ──────────────────────────────────────────────────────────────────
@mcp.tool(
    name="create_gouvernorat",
    description="Create a new gouvernorat record in the database. Only code and nom_fr are required.",
)
def create_gouvernorat(
    code: str,
    nom_fr: str,
    nom_ar:     Optional[str]   = None,
    region:     Optional[str]   = None,
    superficie: Optional[float] = None,
    population: Optional[int]   = None,
    chef_lieu:  Optional[str]   = None,
    latitude:   Optional[float] = None,
    longitude:  Optional[float] = None,
) -> dict:
    """
    Create a new gouvernorat record in the database.

    Args:
        code:       Short code (e.g. 'TUN').
        nom_fr:     French name (required).
        nom_ar:     Arabic name (optional).
        region:     Region name (optional).
        superficie: Area in km² (optional).
        population: Population count (optional).
        chef_lieu:  Capital city name (optional).
        latitude:   Latitude coordinate (optional).
        longitude:  Longitude coordinate (optional).

    Returns:
        The newly created gouvernorat as a dict.
    """
    with get_db() as db:
        new_gov = Gouvernorat(
            code=code,
            nom_fr=nom_fr,
            nom_ar=nom_ar,
            region=region,
            superficie=Decimal(str(superficie)) if superficie is not None else None,
            population=population,
            chef_lieu=chef_lieu,
            latitude=Decimal(str(latitude))   if latitude   is not None else None,
            longitude=Decimal(str(longitude)) if longitude  is not None else None,
        )
        db.add(new_gov)
        db.commit()
        db.refresh(new_gov)
        return _row_to_dict(new_gov)


# ── UPDATE ──────────────────────────────────────────────────────────────────
@mcp.tool(
    name="update_gouvernorat",
    description="Partially update an existing gouvernorat by ID. Only the fields you provide will be changed.",
)
def update_gouvernorat(
    gouvernorat_id: int,
    code:       Optional[str]   = None,
    nom_fr:     Optional[str]   = None,
    nom_ar:     Optional[str]   = None,
    region:     Optional[str]   = None,
    superficie: Optional[float] = None,
    population: Optional[int]   = None,
    chef_lieu:  Optional[str]   = None,
    latitude:   Optional[float] = None,
    longitude:  Optional[float] = None,
) -> dict:
    """
    Partially update an existing gouvernorat (only provided fields are changed).

    Args:
        gouvernorat_id: ID of the record to update.
        code:           New short code (optional).
        nom_fr:         New French name (optional).
        nom_ar:         New Arabic name (optional).
        region:         New region (optional).
        superficie:     New area in km² (optional).
        population:     New population (optional).
        chef_lieu:      New capital city (optional).
        latitude:       New latitude (optional).
        longitude:      New longitude (optional).

    Returns:
        The updated gouvernorat as a dict, or an error if not found.
    """
    with get_db() as db:
        row = db.query(Gouvernorat).filter(Gouvernorat.id == gouvernorat_id).first()
        if row is None:
            return {"error": f"Gouvernorat with id={gouvernorat_id} not found."}

        updates = {
            "code":       code,
            "nom_fr":     nom_fr,
            "nom_ar":     nom_ar,
            "region":     region,
            "superficie": Decimal(str(superficie)) if superficie is not None else None,
            "population": population,
            "chef_lieu":  chef_lieu,
            "latitude":   Decimal(str(latitude))   if latitude   is not None else None,
            "longitude":  Decimal(str(longitude))  if longitude  is not None else None,
        }
        for key, value in updates.items():
            if value is not None:
                setattr(row, key, value)

        db.commit()
        db.refresh(row)
        return _row_to_dict(row)


# ── DELETE ──────────────────────────────────────────────────────────────────
@mcp.tool(
    name="delete_gouvernorat",
    description="Permanently delete a gouvernorat record from the database by its ID.",
)
def delete_gouvernorat(gouvernorat_id: int) -> dict:
    """
    Delete a gouvernorat by ID.

    Args:
        gouvernorat_id: ID of the record to delete.

    Returns:
        A success message or an error if not found.
    """
    with get_db() as db:
        row = db.query(Gouvernorat).filter(Gouvernorat.id == gouvernorat_id).first()
        if row is None:
            return {"error": f"Gouvernorat with id={gouvernorat_id} not found."}
        db.delete(row)
        db.commit()
        return {"message": f"Gouvernorat id={gouvernorat_id} deleted successfully."}


# ── TOP POPULATION VIEW ─────────────────────────────────────────────────────
@mcp.tool(
    name="get_top_population",
    description="Query the v_top_population database view and return gouvernorats ranked by population in descending order.",
)
def get_top_population() -> list[dict]:
    """
    Query the `v_top_population` database view.
    Returns gouvernorats ranked by population (descending).

    Returns:
        List of dicts from the view.
    """
    with get_db() as db:
        result = db.execute(text("SELECT * FROM v_top_population")).fetchall()
        return [dict(row._mapping) for row in result]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio")

    if transport == "sse":
        # Docker / remote agent mode — exposes HTTP SSE endpoint
        host = os.getenv("MCP_HOST", "0.0.0.0")
        port = int(os.getenv("MCP_PORT", "8001"))
        mcp.settings.host = host
        mcp.settings.port = port
        print(f"[mcp-crud-sql] Starting SSE server on http://{host}:{port}/sse")
        mcp.run(transport="sse")
    else:
        # Local mode — stdio for Claude Desktop / MCP CLI
        mcp.run(transport="stdio")
