"""Extensible medical terminology resources for PolicyGraph Sentinel Module 3."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Protocol


@dataclass(frozen=True)
class TerminologyEntry:
    """Canonical medical concept with abbreviations and synonyms."""

    canonical_term: str
    concept_id: Optional[str] = None
    category: str = "clinical_concept"
    abbreviations: tuple[str, ...] = ()
    synonyms: tuple[str, ...] = ()
    case_sensitive_abbreviations: Optional[bool] = None


@dataclass(frozen=True)
class AmbiguousTermEntry:
    """Represents a medical term/abbreviation with multiple clinical meanings."""

    term: str
    candidate_meanings: tuple[str, ...]
    reason: str
    require_uppercase: bool = True
    resource_name: str = "default_medical_lexicon"


@dataclass(frozen=True)
class TermLookupMatch:
    """Resolved candidate from one or more terminology resources."""

    surface_form: str
    is_abbreviation: bool
    is_ambiguous: bool
    resource_name: str
    canonical_term: Optional[str] = None
    concept_id: Optional[str] = None
    category: str = "clinical_concept"
    candidate_meanings: tuple[str, ...] = ()
    ambiguity_reason: Optional[str] = None
    require_uppercase: bool = False


class TerminologyResource(Protocol):
    """Protocol allowing external medical dictionaries (UMLS, SNOMED, JSON) to plug in."""

    name: str

    def get_entries(self) -> list[TerminologyEntry]:
        """Return unambiguous canonical concept entries provided by this resource."""

    def get_ambiguous_terms(self) -> list[AmbiguousTermEntry]:
        """Return known ambiguous terms/abbreviations provided by this resource."""


class DictionaryTerminologyResource:
    """In-memory terminology resource backed by structured `TerminologyEntry` lists."""

    def __init__(
        self,
        name: str,
        entries: Optional[list[TerminologyEntry]] = None,
        ambiguous_terms: Optional[list[AmbiguousTermEntry]] = None,
    ) -> None:
        self.name = name
        self._entries = list(entries or [])
        self._ambiguous_terms = list(ambiguous_terms or [])

    def get_entries(self) -> list[TerminologyEntry]:
        return list(self._entries)

    def get_ambiguous_terms(self) -> list[AmbiguousTermEntry]:
        return list(self._ambiguous_terms)


class JsonFileTerminologyResource:
    """Loads medical terminology entries and ambiguous terms from a JSON file."""

    def __init__(self, path: Path, name: Optional[str] = None) -> None:
        self.path = path
        self.name = name or path.stem
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Terminology JSON file must contain an object: {path}")

        self._entries: list[TerminologyEntry] = []
        for raw in payload.get("entries", []):
            self._entries.append(
                TerminologyEntry(
                    canonical_term=str(raw["canonical_term"]),
                    concept_id=raw.get("concept_id"),
                    category=str(raw.get("category", "clinical_concept")),
                    abbreviations=tuple(raw.get("abbreviations", [])),
                    synonyms=tuple(raw.get("synonyms", [])),
                    case_sensitive_abbreviations=raw.get("case_sensitive_abbreviations"),
                )
            )

        self._ambiguous_terms: list[AmbiguousTermEntry] = []
        for raw in payload.get("ambiguous_terms", []):
            self._ambiguous_terms.append(
                AmbiguousTermEntry(
                    term=str(raw["term"]),
                    candidate_meanings=tuple(raw["candidate_meanings"]),
                    reason=str(
                        raw.get(
                            "reason",
                            f"Ambiguous medical term '{raw['term']}' has multiple possible meanings.",
                        )
                    ),
                    require_uppercase=bool(raw.get("require_uppercase", True)),
                    resource_name=self.name,
                )
            )

    def get_entries(self) -> list[TerminologyEntry]:
        return list(self._entries)

    def get_ambiguous_terms(self) -> list[AmbiguousTermEntry]:
        return list(self._ambiguous_terms)


@dataclass
class CompiledTerminologyIndex:
    """Compiled lookup index across one or more `TerminologyResource` instances."""

    matches_by_key: dict[str, list[TermLookupMatch]] = field(default_factory=dict)

    @classmethod
    def from_resources(cls, resources: list[TerminologyResource]) -> "CompiledTerminologyIndex":
        index = cls()
        raw_bucket: dict[str, list[TermLookupMatch]] = {}

        def _add(key: str, match: TermLookupMatch) -> None:
            raw_bucket.setdefault(key.lower(), []).append(match)

        for resource in resources:
            for amb in resource.get_ambiguous_terms():
                _add(
                    amb.term,
                    TermLookupMatch(
                        surface_form=amb.term,
                        is_abbreviation=True,
                        is_ambiguous=True,
                        resource_name=resource.name,
                        candidate_meanings=amb.candidate_meanings,
                        ambiguity_reason=amb.reason,
                        require_uppercase=amb.require_uppercase,
                    ),
                )

            for entry in resource.get_entries():
                # Exact canonical form (so canonical concepts can still be tagged with concept_id)
                _add(
                    entry.canonical_term,
                    TermLookupMatch(
                        surface_form=entry.canonical_term,
                        is_abbreviation=False,
                        is_ambiguous=False,
                        resource_name=resource.name,
                        canonical_term=entry.canonical_term,
                        concept_id=entry.concept_id,
                        category=entry.category,
                        require_uppercase=False,
                    ),
                )

                for abbr in entry.abbreviations:
                    # Short 1-2 letter abbreviations (e.g. MI, CT, ED, PA, BP) require uppercase
                    # unless explicitly overridden, avoiding collisions with English words/units.
                    require_upper = (
                        entry.case_sensitive_abbreviations
                        if entry.case_sensitive_abbreviations is not None
                        else len(abbr) <= 2
                    )
                    _add(
                        abbr,
                        TermLookupMatch(
                            surface_form=abbr,
                            is_abbreviation=True,
                            is_ambiguous=False,
                            resource_name=resource.name,
                            canonical_term=entry.canonical_term,
                            concept_id=entry.concept_id,
                            category=entry.category,
                            require_uppercase=require_upper,
                        ),
                    )

                for syn in entry.synonyms:
                    require_upper = len(syn) <= 2 and syn.isupper()
                    _add(
                        syn,
                        TermLookupMatch(
                            surface_form=syn,
                            is_abbreviation=False,
                            is_ambiguous=False,
                            resource_name=resource.name,
                            canonical_term=entry.canonical_term,
                            concept_id=entry.concept_id,
                            category=entry.category,
                            require_uppercase=require_upper,
                        ),
                    )

        # Reconcile collisions across resources: conflicting canonical terms -> ambiguous.
        for key, candidates in raw_bucket.items():
            ambiguous_candidates = [c for c in candidates if c.is_ambiguous]
            unambiguous_candidates = [c for c in candidates if not c.is_ambiguous]

            if ambiguous_candidates:
                merged_meanings: list[str] = []
                for c in ambiguous_candidates:
                    for m in c.candidate_meanings:
                        if m not in merged_meanings:
                            merged_meanings.append(m)
                for c in unambiguous_candidates:
                    if c.canonical_term and c.canonical_term not in merged_meanings:
                        merged_meanings.append(c.canonical_term)
                primary = ambiguous_candidates[0]
                index.matches_by_key[key] = [
                    TermLookupMatch(
                        surface_form=primary.surface_form,
                        is_abbreviation=primary.is_abbreviation,
                        is_ambiguous=True,
                        resource_name=primary.resource_name,
                        candidate_meanings=tuple(merged_meanings),
                        ambiguity_reason=primary.ambiguity_reason
                        or f"Term '{primary.surface_form}' has multiple clinical meanings.",
                        require_uppercase=primary.require_uppercase,
                    )
                ]
                continue

            distinct_canonicals = {
                (c.canonical_term or "").lower(): c for c in unambiguous_candidates
            }
            if len(distinct_canonicals) > 1:
                meanings = tuple(
                    c.canonical_term for c in unambiguous_candidates if c.canonical_term
                )
                first = unambiguous_candidates[0]
                index.matches_by_key[key] = [
                    TermLookupMatch(
                        surface_form=first.surface_form,
                        is_abbreviation=first.is_abbreviation,
                        is_ambiguous=True,
                        resource_name=",".join(
                            sorted({c.resource_name for c in unambiguous_candidates})
                        ),
                        candidate_meanings=meanings,
                        ambiguity_reason=(
                            f"Conflicting terminology mappings across resources for "
                            f"'{first.surface_form}': {', '.join(meanings)}."
                        ),
                        require_uppercase=any(c.require_uppercase for c in unambiguous_candidates),
                    )
                ]
            else:
                # Single canonical concept across resources (prefer latest registered resource).
                index.matches_by_key[key] = [unambiguous_candidates[-1]]

        return index


def build_default_medical_terminology_resource() -> DictionaryTerminologyResource:
    """Create the baseline open clinical terminology dictionary (no proprietary CPT/MCG text)."""
    entries = [
        TerminologyEntry(
            canonical_term="Myocardial Infarction",
            concept_id="PGS:COND:MYOCARDIAL_INFARCTION",
            category="diagnosis",
            abbreviations=("MI",),
            synonyms=("heart attack",),
        ),
        TerminologyEntry(
            canonical_term="Acute Myocardial Infarction",
            concept_id="PGS:COND:ACUTE_MYOCARDIAL_INFARCTION",
            category="diagnosis",
            abbreviations=("AMI",),
            synonyms=("acute heart attack",),
        ),
        TerminologyEntry(
            canonical_term="Hypertension",
            concept_id="PGS:COND:HYPERTENSION",
            category="diagnosis",
            abbreviations=("HTN",),
            synonyms=("high blood pressure", "elevated blood pressure"),
        ),
        TerminologyEntry(
            canonical_term="Hypotension",
            concept_id="PGS:COND:HYPOTENSION",
            category="diagnosis",
            synonyms=("low blood pressure",),
        ),
        TerminologyEntry(
            canonical_term="Magnetic Resonance Imaging",
            concept_id="PGS:PROC:MRI",
            category="imaging",
            abbreviations=("MRI",),
            synonyms=("mr imaging", "nuclear magnetic resonance imaging"),
        ),
        TerminologyEntry(
            canonical_term="Magnetic Resonance Angiography",
            concept_id="PGS:PROC:MRA",
            category="imaging",
            abbreviations=("MRA",),
            synonyms=("mr angiography",),
        ),
        TerminologyEntry(
            canonical_term="Computed Tomography",
            concept_id="PGS:PROC:CT",
            category="imaging",
            abbreviations=("CT",),
            synonyms=("cat scan", "computed axial tomography"),
        ),
        TerminologyEntry(
            canonical_term="Computed Tomography Angiography",
            concept_id="PGS:PROC:CTA",
            category="imaging",
            abbreviations=("CTA",),
            synonyms=("ct angiography",),
        ),
        TerminologyEntry(
            canonical_term="Body Mass Index",
            concept_id="PGS:MEAS:BMI",
            category="measurement",
            abbreviations=("BMI",),
            synonyms=("quetelet index",),
        ),
        TerminologyEntry(
            canonical_term="Visual Analog Scale",
            concept_id="PGS:MEAS:VAS",
            category="measurement",
            abbreviations=("VAS",),
            synonyms=("visual analogue scale",),
        ),
        TerminologyEntry(
            canonical_term="Left Ventricular Ejection Fraction",
            concept_id="PGS:MEAS:LVEF",
            category="measurement",
            abbreviations=("LVEF",),
            synonyms=("ejection fraction",),
        ),
        TerminologyEntry(
            canonical_term="Hemoglobin A1c",
            concept_id="PGS:MEAS:HBA1C",
            category="measurement",
            abbreviations=("HbA1c", "A1C"),
            synonyms=("glycated hemoglobin", "glycosylated hemoglobin"),
        ),
        TerminologyEntry(
            canonical_term="Oxygen Saturation",
            concept_id="PGS:MEAS:SPO2",
            category="measurement",
            abbreviations=("SpO2", "SaO2"),
            synonyms=("pulse oximetry saturation",),
        ),
        TerminologyEntry(
            canonical_term="Blood Pressure",
            concept_id="PGS:MEAS:BP",
            category="measurement",
            abbreviations=("BP",),
        ),
        TerminologyEntry(
            canonical_term="Systolic Blood Pressure",
            concept_id="PGS:MEAS:SBP",
            category="measurement",
            abbreviations=("SBP",),
        ),
        TerminologyEntry(
            canonical_term="Diastolic Blood Pressure",
            concept_id="PGS:MEAS:DBP",
            category="measurement",
            abbreviations=("DBP",),
        ),
        TerminologyEntry(
            canonical_term="Chronic Obstructive Pulmonary Disease",
            concept_id="PGS:COND:COPD",
            category="diagnosis",
            abbreviations=("COPD",),
        ),
        TerminologyEntry(
            canonical_term="Gastroesophageal Reflux Disease",
            concept_id="PGS:COND:GERD",
            category="diagnosis",
            abbreviations=("GERD",),
            synonyms=("acid reflux disease",),
        ),
        TerminologyEntry(
            canonical_term="Congestive Heart Failure",
            concept_id="PGS:COND:CHF",
            category="diagnosis",
            abbreviations=("CHF",),
        ),
        TerminologyEntry(
            canonical_term="Coronary Artery Disease",
            concept_id="PGS:COND:CAD",
            category="diagnosis",
            abbreviations=("CAD",),
            synonyms=("ischemic heart disease",),
        ),
        TerminologyEntry(
            canonical_term="Obstructive Sleep Apnea",
            concept_id="PGS:COND:OSA",
            category="diagnosis",
            abbreviations=("OSA",),
        ),
        TerminologyEntry(
            canonical_term="Chronic Kidney Disease",
            concept_id="PGS:COND:CKD",
            category="diagnosis",
            abbreviations=("CKD",),
            synonyms=("chronic renal disease",),
        ),
        TerminologyEntry(
            canonical_term="Acute Kidney Injury",
            concept_id="PGS:COND:AKI",
            category="diagnosis",
            abbreviations=("AKI",),
            synonyms=("acute renal failure",),
        ),
        TerminologyEntry(
            canonical_term="Type 1 Diabetes Mellitus",
            concept_id="PGS:COND:T1DM",
            category="diagnosis",
            abbreviations=("T1DM",),
            synonyms=("type 1 diabetes", "insulin-dependent diabetes mellitus"),
        ),
        TerminologyEntry(
            canonical_term="Type 2 Diabetes Mellitus",
            concept_id="PGS:COND:T2DM",
            category="diagnosis",
            abbreviations=("T2DM",),
            synonyms=("type 2 diabetes", "non-insulin-dependent diabetes mellitus"),
        ),
        TerminologyEntry(
            canonical_term="Lumbar Radiculopathy",
            concept_id="PGS:COND:LUMBAR_RADICULOPATHY",
            category="diagnosis",
            synonyms=("sciatica",),
        ),
        TerminologyEntry(
            canonical_term="Cervical Radiculopathy",
            concept_id="PGS:COND:CERVICAL_RADICULOPATHY",
            category="diagnosis",
        ),
        TerminologyEntry(
            canonical_term="Emergency Department",
            concept_id="PGS:LOC:ED",
            category="care_setting",
            abbreviations=("ED", "ER"),
            synonyms=("emergency room",),
        ),
        TerminologyEntry(
            canonical_term="Prior Authorization",
            concept_id="PGS:ADMIN:PRIOR_AUTH",
            category="authorization",
            abbreviations=("PA",),
            synonyms=("preauthorization", "pre-authorization", "prior approval"),
        ),
        TerminologyEntry(
            canonical_term="Nonsteroidal Anti-Inflammatory Drug",
            concept_id="PGS:TX:NSAID",
            category="treatment",
            abbreviations=("NSAID", "NSAIDs"),
        ),
    ]

    ambiguous_terms = [
        AmbiguousTermEntry(
            term="MS",
            candidate_meanings=(
                "Multiple Sclerosis",
                "Mitral Stenosis",
                "Musculoskeletal",
                "Morphine Sulfate",
            ),
            reason="Abbreviation 'MS' has multiple incompatible clinical meanings.",
            require_uppercase=True,
        ),
        AmbiguousTermEntry(
            term="PT",
            candidate_meanings=("Physical Therapy", "Prothrombin Time", "Patient"),
            reason="Abbreviation 'PT' may refer to Physical Therapy, Prothrombin Time, or Patient.",
            require_uppercase=True,
        ),
        AmbiguousTermEntry(
            term="PE",
            candidate_meanings=(
                "Pulmonary Embolism",
                "Physical Examination",
                "Pleural Effusion",
            ),
            reason="Abbreviation 'PE' may refer to Pulmonary Embolism, Physical Examination, or Pleural Effusion.",
            require_uppercase=True,
        ),
        AmbiguousTermEntry(
            term="RA",
            candidate_meanings=("Rheumatoid Arthritis", "Right Atrium", "Room Air"),
            reason="Abbreviation 'RA' may refer to Rheumatoid Arthritis, Right Atrium, or Room Air.",
            require_uppercase=True,
        ),
        AmbiguousTermEntry(
            term="CA",
            candidate_meanings=("Cancer / Carcinoma", "Calcium", "Cardiac Arrest"),
            reason="Abbreviation 'CA' may refer to Cancer/Carcinoma, Calcium, or Cardiac Arrest.",
            require_uppercase=True,
        ),
        AmbiguousTermEntry(
            term="DM",
            candidate_meanings=("Diabetes Mellitus", "Dermatomyositis", "Diastolic Murmur"),
            reason="Abbreviation 'DM' may refer to Diabetes Mellitus, Dermatomyositis, or Diastolic Murmur.",
            require_uppercase=True,
        ),
        AmbiguousTermEntry(
            term="BS",
            candidate_meanings=("Blood Sugar", "Bowel Sounds", "Breath Sounds"),
            reason="Abbreviation 'BS' has multiple clinical meanings.",
            require_uppercase=True,
        ),
        AmbiguousTermEntry(
            term="CP",
            candidate_meanings=("Chest Pain", "Cerebral Palsy", "Chronic Pancreatitis"),
            reason="Abbreviation 'CP' has multiple clinical meanings.",
            require_uppercase=True,
        ),
    ]

    return DictionaryTerminologyResource(
        name="default_medical_lexicon",
        entries=entries,
        ambiguous_terms=ambiguous_terms,
    )
