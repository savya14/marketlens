"""Resolved metrics: `financial_facts` rows in, one value per metric and fiscal period out.

Pure: no database, no network (spec xbrl-facts.md 2). This module holds the concept map (spec 5),
which says which concepts make up each metric, and, from step S5, the resolution rules of spec 6.
"""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from marketlens.core.errors import MarketLensError
from marketlens.ingestion.xbrl import FACT_TAXONOMIES

RESOLVER_VERSION = "1"  # recorded on every metrics_resolved row; bump it when the output changes

_CONCEPT = re.compile(r"(?P<taxonomy>[a-z][a-z-]*):(?P<name>[A-Za-z][A-Za-z0-9]*)")


class ConceptMapError(MarketLensError):
    """config/concept_map.yaml is missing, not YAML, or breaks a rule of spec section 5."""


class MetricSpec(BaseModel):
    """One canonical metric: what it is, its unit, and its concepts in priority order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    label: str
    kind: Literal["flow", "stock"]
    unit: Literal["USD", "shares", "USD/shares"]
    additive: bool = True
    choice: Literal["period", "company"] = "period"
    concepts: tuple[str, ...]

    @field_validator("concepts")
    @classmethod
    def _concepts_are_valid(cls, concepts: tuple[str, ...]) -> tuple[str, ...]:
        return validate_concepts(concepts)


class Override(BaseModel):
    """A company's change to a metric's concept list."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["replace", "prepend", "append"] = "replace"
    concepts: tuple[str, ...]

    @field_validator("concepts")
    @classmethod
    def _concepts_are_valid(cls, concepts: tuple[str, ...]) -> tuple[str, ...]:
        return validate_concepts(concepts)


class ConceptMap(BaseModel):
    """config/concept_map.yaml (spec 5): metrics and per-company overrides."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    metrics: Mapping[str, MetricSpec]
    overrides: Mapping[str, Mapping[str, Override]] = {}

    @model_validator(mode="after")
    def _overrides_name_known_metrics(self) -> "ConceptMap":
        for ticker, changes in self.overrides.items():
            unknown = sorted(set(changes) - set(self.metrics))
            if unknown:
                raise ValueError(f"overrides for {ticker} name unknown metrics {unknown}")
        return self

    def concepts_for(self, metric: str, ticker: str) -> tuple[str, ...]:
        """The concept list for one company: the shared list changed by its override, if any."""
        shared = self.metrics[metric].concepts
        override = self.overrides.get(ticker, {}).get(metric)
        if override is None:
            return shared
        if override.mode == "replace":
            combined = override.concepts
        elif override.mode == "prepend":
            combined = override.concepts + shared
        else:
            combined = shared + override.concepts
        return tuple(dict.fromkeys(combined))  # a concept named twice keeps its first place


def validate_concepts(concepts: tuple[str, ...]) -> tuple[str, ...]:
    """At least one `taxonomy:Name`, taxonomy one we keep, none twice (spec 5)."""
    if not concepts:
        raise ValueError("a metric needs at least one concept")
    for concept in concepts:
        match = _CONCEPT.fullmatch(concept)
        if match is None:
            raise ValueError(f"{concept!r} is not 'taxonomy:Concept'")
        if match["taxonomy"] not in FACT_TAXONOMIES:
            raise ValueError(f"{concept!r}: taxonomy must be one of {FACT_TAXONOMIES}")
    if len(set(concepts)) != len(concepts):
        raise ValueError("a concept is listed twice")
    return concepts


def load_concept_map(path: Path) -> ConceptMap:
    """Read and validate the concept map; any problem is a `ConceptMapError` naming the file."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ConceptMapError(f"concept map not found: {path}") from exc
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConceptMapError(f"concept map is not valid YAML: {path}") from exc
    try:
        return ConceptMap.model_validate(document)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise ConceptMapError(f"{path}: {problems}") from exc
