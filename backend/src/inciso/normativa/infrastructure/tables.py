"""Tablas de la normativa (ADR-0007): normas, fragmentos y sus vectores."""

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR

from inciso.database import metadata

SHA256_HEX = "^[0-9a-f]{64}$"

norms = Table(
    "norms",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("portal_id", Integer, nullable=False, unique=True),
    Column("short_name", String(40), nullable=False, unique=True),
    Column("number", Integer, nullable=False),
    Column("year", SmallInteger, nullable=False),
    Column("topic", Text, nullable=False),
    Column("source_url", Text, nullable=False),
    Column("retrieved_at", DateTime(timezone=True), nullable=False),
    Column("text_sha256", String(64), nullable=False),
    # Huella de los fragmentos: si no cambió, la reingesta no toca la norma ni sus vectores.
    Column("fragments_sha256", String(64), nullable=False),
    Column("last_amendment_norm", String(40), nullable=True),
    Column("last_amendment_published_on", Date, nullable=True),
    Column("ingested_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("number > 0 AND portal_id > 0", name="ids_positive"),
    CheckConstraint("year BETWEEN 1900 AND 2100", name="year_plausible"),
    CheckConstraint(f"text_sha256 ~ '{SHA256_HEX}'", name="text_sha256_hex"),
    CheckConstraint(f"fragments_sha256 ~ '{SHA256_HEX}'", name="fragments_sha256_hex"),
    CheckConstraint(
        "(last_amendment_norm IS NULL) = (last_amendment_published_on IS NULL)",
        name="last_amendment_complete",
    ),
)

# array_to_string figura como STABLE porque con otros tipos depende de la configuración, y
# una columna calculada exige funciones IMMUTABLE. Con texto es inmutable: la migración 0003
# crea esta envoltura.
JOIN_HEADINGS = "inciso_join_headings"
SEARCH_VECTOR = (
    f"setweight(to_tsvector('spanish'::regconfig, {JOIN_HEADINGS}(headings)), 'A') || "
    "setweight(to_tsvector('spanish'::regconfig, text), 'B')"
)

fragments = Table(
    "fragments",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("norm_id", Integer, ForeignKey("norms.id", ondelete="CASCADE"), nullable=False),
    Column("position", Integer, nullable=False),
    Column("provision", String(200), nullable=False),
    Column("annex", String(40), nullable=True),
    Column("incisos", ARRAY(String(10)), nullable=False, server_default=text("'{}'")),
    Column("headings", ARRAY(Text), nullable=False, server_default=text("'{}'")),
    Column("text", Text, nullable=False),
    Column("text_sha256", String(64), nullable=False),
    # Lista de {"norm", "published_on"}: se guarda y se muestra con la cita, no se consulta
    # por sus partes, así que no justifica una tabla propia.
    Column("amendments", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("in_force", Boolean, nullable=False),
    # Índice de texto completo en español ("facturas" encuentra "factura"). Lo calcula la base,
    # así nunca queda desincronizado del texto. Los títulos pesan más (A) que el texto (B).
    Column(
        "search_vector",
        TSVECTOR,
        Computed(SEARCH_VECTOR, persisted=True),
        nullable=False,
    ),
    UniqueConstraint("norm_id", "position", name="uq_fragments_norm_id_position"),
    CheckConstraint("position >= 0", name="position_non_negative"),
    CheckConstraint("char_length(text) > 0", name="text_not_empty"),
    CheckConstraint(f"text_sha256 ~ '{SHA256_HEX}'", name="text_sha256_hex"),
    CheckConstraint("jsonb_typeof(amendments) = 'array'", name="amendments_is_array"),
    Index("ix_fragments_search_vector", "search_vector", postgresql_using="gin"),
)

fragment_embeddings = Table(
    "fragment_embeddings",
    metadata,
    Column(
        "fragment_id",
        BigInteger,
        ForeignKey("fragments.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    # Cada vector guarda con qué modelo se calculó: vectores de modelos distintos no son
    # comparables, y cambiar de modelo obliga a recalcular (ADR-0002).
    Column("model", String(100), primary_key=True),
    Column("dimensions", SmallInteger, nullable=False),
    # Sin dimensión fija: el modelo se elige midiendo (sprint 3). El índice HNSW, que sí la
    # necesita, se crea por modelo con un índice parcial cuando el modelo esté elegido.
    Column("embedding", VECTOR(), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("dimensions BETWEEN 1 AND 4096", name="dimensions_range"),
    CheckConstraint("vector_dims(embedding) = dimensions", name="embedding_matches_dimensions"),
)
