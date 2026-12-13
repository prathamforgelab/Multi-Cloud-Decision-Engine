"""SQLAlchemy ORM models aligned with specs/API_AND_DATABASE_SPEC.md."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    projects: Mapped[list["Project"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    pending_blob_uploads: Mapped[list["PendingBlobUpload"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    session_kind: Mapped[str] = mapped_column(String(16), default="user", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(back_populates="sessions")


class PendingBlobUpload(Base):
    __tablename__ = "pending_blob_uploads"

    upload_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.project_id", ondelete="CASCADE"), nullable=False, index=True
    )
    pathname: Mapped[str] = mapped_column(String(512), nullable=False)
    blob_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    expected_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), default="application/zip", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cleaned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="pending_blob_uploads")
    project: Mapped["Project"] = relationship(back_populates="pending_blob_uploads")


class RateLimitCounter(Base):
    __tablename__ = "rate_limit_counters"

    bucket_key: Mapped[str] = mapped_column(String(200), primary_key=True)
    window_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class Project(Base):
    __tablename__ = "projects"

    project_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    input_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="created")
    environment_tag: Mapped[str] = mapped_column(String(32), default="DEMO")
    retention_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    user: Mapped["User"] = relationship(back_populates="projects")
    sources: Mapped[list["Source"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    requirement_profiles: Mapped[list["RequirementProfile"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    architectures: Mapped[list["Architecture"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    artifacts: Mapped[list["Artifact"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    pending_blob_uploads: Mapped[list["PendingBlobUpload"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class Source(Base):
    __tablename__ = "sources"

    source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.project_id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    repo_ref: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    archive_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="completed")
    inventory_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    safety_report_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="sources")
    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.project_id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("sources.source_id", ondelete="CASCADE"), nullable=True
    )
    analyzer_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed")
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="analysis_runs")
    source: Mapped[Optional["Source"]] = relationship(back_populates="analysis_runs")
    components: Mapped[list["Component"]] = relationship(
        back_populates="analysis_run", cascade="all, delete-orphan"
    )
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="analysis_run", cascade="all, delete-orphan"
    )


class Component(Base):
    __tablename__ = "components"

    component_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)

    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="components")
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="component", cascade="all, delete-orphan"
    )


class Finding(Base):
    __tablename__ = "findings"

    finding_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    component_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("components.component_id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    capability: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    evidence_path: Mapped[str] = mapped_column(String(512), nullable=False)
    evidence_excerpt_sanitized: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    analyzer_version: Mapped[str] = mapped_column(String(64), nullable=False)
    user_status: Mapped[str] = mapped_column(String(32), default="needs_confirmation")
    warning: Mapped[str] = mapped_column(Text, default="")
    edited_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    component: Mapped["Component"] = relationship(back_populates="findings")
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="findings")


class RequirementProfile(Base):
    __tablename__ = "requirement_profiles"

    profile_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.project_id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    workload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    regions_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    constraints_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    weights_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    sources_map_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="requirement_profiles")


class Provider(Base):
    __tablename__ = "providers"

    provider_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    geography: Mapped[str] = mapped_column(String(120), nullable=False)

    regions: Mapped[list["Region"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )
    services: Mapped[list["Service"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )


class Region(Base):
    __tablename__ = "regions"

    region_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("providers.provider_id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    geography: Mapped[str] = mapped_column(String(32), nullable=False)
    is_india_region: Mapped[bool] = mapped_column(Boolean, default=False)

    provider: Mapped["Provider"] = relationship(back_populates="regions")
    price_records: Mapped[list["PriceRecord"]] = relationship(
        back_populates="region", cascade="all, delete-orphan"
    )


class Service(Base):
    __tablename__ = "services"

    service_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("providers.provider_id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    attributes_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    limitations_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    catalogue_version: Mapped[str] = mapped_column(String(64), nullable=False)
    supported_for_terraform: Mapped[bool] = mapped_column(Boolean, default=True)

    provider: Mapped["Provider"] = relationship(back_populates="services")
    capabilities: Mapped[list["Capability"]] = relationship(
        back_populates="service", cascade="all, delete-orphan"
    )
    price_records: Mapped[list["PriceRecord"]] = relationship(
        back_populates="service", cascade="all, delete-orphan"
    )


class Capability(Base):
    __tablename__ = "capabilities"

    capability_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    service_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("services.service_id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    attributes_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    service: Mapped["Service"] = relationship(back_populates="capabilities")


class PriceRecord(Base):
    __tablename__ = "price_records"

    price_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    service_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("services.service_id", ondelete="CASCADE"), nullable=False
    )
    region_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("regions.region_id", ondelete="CASCADE"), nullable=False
    )
    sku_meter: Mapped[str] = mapped_column(String(120), nullable=False)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity_formula: Mapped[str] = mapped_column(String(120), nullable=False)
    unit_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    tier: Mapped[str] = mapped_column(String(64), default="demo-standard")
    model: Mapped[str] = mapped_column(String(64), default="synthetic-fixture")
    effective_date: Mapped[str] = mapped_column(String(32), default="2026-01-15")
    source_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    retrieved_at: Mapped[str] = mapped_column(String(64), default="2026-01-15T00:00:00Z")
    adapter_version: Mapped[str] = mapped_column(String(64), default="fixture-pricing-v1")
    fixture_flag: Mapped[bool] = mapped_column(Boolean, default=True)

    service: Mapped["Service"] = relationship(back_populates="price_records")
    region: Mapped["Region"] = relationship(back_populates="price_records")


class Architecture(Base):
    __tablename__ = "architectures"

    architecture_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.project_id", ondelete="CASCADE"), nullable=False, index=True
    )
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    providers_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    hybrid: Mapped[bool] = mapped_column(Boolean, default=False)
    feasible: Mapped[bool] = mapped_column(Boolean, default=True)
    total_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rank_position: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    estimate_status: Mapped[str] = mapped_column(String(32), default="complete")
    monthly_cost_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    monthly_cost_min_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    monthly_cost_max_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cost_breakdown_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    warnings_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    assumptions_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    sensitivity_notes_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    pattern_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="architectures")
    nodes: Mapped[list["ArchNode"]] = relationship(
        back_populates="architecture", cascade="all, delete-orphan"
    )
    edges: Mapped[list["ArchEdge"]] = relationship(
        back_populates="architecture", cascade="all, delete-orphan"
    )
    score_dimensions: Mapped[list["ScoreDimension"]] = relationship(
        back_populates="architecture", cascade="all, delete-orphan"
    )
    explanations: Mapped[list["Explanation"]] = relationship(
        back_populates="architecture", cascade="all, delete-orphan"
    )
    artifacts: Mapped[list["Artifact"]] = relationship(
        back_populates="architecture", cascade="all, delete-orphan"
    )


class ArchNode(Base):
    __tablename__ = "nodes"

    node_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    architecture_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("architectures.architecture_id", ondelete="CASCADE"), nullable=False, index=True
    )
    stable_id: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    service_id: Mapped[str] = mapped_column(String(64), nullable=False)
    service_name: Mapped[str] = mapped_column(String(160), nullable=False)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    position_x: Mapped[float] = mapped_column(Float, default=0.0)
    position_y: Mapped[float] = mapped_column(Float, default=0.0)
    position_z: Mapped[float] = mapped_column(Float, default=0.0)
    attributes_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    architecture: Mapped["Architecture"] = relationship(back_populates="nodes")


class ArchEdge(Base):
    __tablename__ = "edges"

    edge_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    architecture_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("architectures.architecture_id", ondelete="CASCADE"), nullable=False, index=True
    )
    stable_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    protocol: Mapped[str] = mapped_column(String(64), nullable=False)
    data_class: Mapped[str] = mapped_column(String(64), nullable=False)
    crosses_boundary: Mapped[bool] = mapped_column(Boolean, default=False)
    egress_note: Mapped[str] = mapped_column(Text, default="")

    architecture: Mapped["Architecture"] = relationship(back_populates="edges")


class ScoreDimension(Base):
    __tablename__ = "score_dimensions"

    score_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    architecture_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("architectures.architecture_id", ondelete="CASCADE"), nullable=False, index=True
    )
    dimension: Mapped[str] = mapped_column(String(64), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False)
    raw_value: Mapped[str] = mapped_column(String(120), nullable=False)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_score: Mapped[float] = mapped_column(Float, nullable=False)
    weighted_contribution: Mapped[float] = mapped_column(Float, nullable=False)
    reason_text: Mapped[str] = mapped_column(Text, nullable=False)

    architecture: Mapped["Architecture"] = relationship(back_populates="score_dimensions")


class Explanation(Base):
    __tablename__ = "explanations"

    explanation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    architecture_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("architectures.architecture_id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)

    architecture: Mapped["Architecture"] = relationship(back_populates="explanations")


class Artifact(Base):
    __tablename__ = "artifacts"

    artifact_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    architecture_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("architectures.architecture_id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.project_id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(32), default="terraform")
    pattern_id: Mapped[str] = mapped_column(String(64), nullable=False)
    supported: Mapped[bool] = mapped_column(Boolean, default=True)
    files_json: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    architecture: Mapped["Architecture"] = relationship(back_populates="artifacts")
    project: Mapped["Project"] = relationship(back_populates="artifacts")
    validation_reports: Mapped[list["ValidationReport"]] = relationship(
        back_populates="artifact", cascade="all, delete-orphan"
    )


class ValidationReport(Base):
    __tablename__ = "validation_reports"

    report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    artifact_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("artifacts.artifact_id", ondelete="CASCADE"), nullable=False
    )
    checks_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    cli_executed: Mapped[bool] = mapped_column(Boolean, default=False)
    tool_version: Mapped[str] = mapped_column(String(120), nullable=False)
    notes_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    artifact: Mapped["Artifact"] = relationship(back_populates="validation_reports")
