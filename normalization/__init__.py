"""Medical terminology normalization components for PolicyGraph Sentinel Module 3."""

from normalization.normalization_schema import (
    CertaintyStatus,
    NormalizationMethod,
    NormalizationSummary,
    NormalizedPolicyResult,
    NormalizedStatement,
    NormalizedTermMapping,
    PreservedClinicalFeatures,
)
from normalization.terminology_normalizer import TerminologyNormalizer
from normalization.terminology_resources import (
    AmbiguousTermEntry,
    CompiledTerminologyIndex,
    DictionaryTerminologyResource,
    JsonFileTerminologyResource,
    TerminologyEntry,
    TerminologyResource,
    build_default_medical_terminology_resource,
)

__all__ = [
    "AmbiguousTermEntry",
    "CertaintyStatus",
    "CompiledTerminologyIndex",
    "DictionaryTerminologyResource",
    "JsonFileTerminologyResource",
    "NormalizationMethod",
    "NormalizationSummary",
    "NormalizedPolicyResult",
    "NormalizedStatement",
    "NormalizedTermMapping",
    "PreservedClinicalFeatures",
    "TerminologyEntry",
    "TerminologyNormalizer",
    "TerminologyResource",
    "build_default_medical_terminology_resource",
]
