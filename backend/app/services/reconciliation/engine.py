"""Deterministic reconciliation engine for SiteSentry delivery verification.

The engine compares digital expectations against physical observations using exact,
normalized string comparison and integer arithmetic. No model decides whether two
records match, no observation without provenance can produce a finding, and any state
that cannot be established deterministically is escalated for human review.

Deliberate Phase 4 scope decisions:

* Only attributes that the project documents actually state are reconciled. A missing
  expected value is not itself a discrepancy; ``missing_evidence`` findings are reserved
  for a missing expected record or missing photographs.
* Unit counts are taken from distinct readable serial numbers across photographs that
  declare the quantity sufficiently observable. This makes duplicate photographs
  harmless and refuses to guess at partial views.
"""

import re
from collections.abc import Iterable

from pydantic import Field

from app.schemas import (
    CertaintyStatus,
    ConditionStatus,
    Equipment,
    Evidence,
    Finding,
    FindingSeverity,
    FindingType,
    InspectionSummary,
    Observation,
    ObservationRole,
    SiteSentryModel,
)

MAX_EVIDENCE_ITEMS_PER_FINDING = 12


class ReconciliationResult(SiteSentryModel):
    """Findings plus deterministic summary for one inspection."""

    inspection_id: str = Field(min_length=1, max_length=64)
    findings: list[Finding] = Field(default_factory=list)
    summary: InspectionSummary


def _normalize(value: str | None) -> str:
    """Case- and punctuation-insensitive form, so 'SWG-480-A' equals 'swg 480 a'."""
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def _identity(equipment: Equipment) -> str | None:
    for candidate in (equipment.model_number, equipment.serial_number, equipment.name):
        normalized = _normalize(candidate)
        if normalized:
            return normalized
    return None


def _unique(values: Iterable[str | None]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        if value is None or not value.strip():
            continue
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        unique.append(value)
    return unique


def _evidence_bundle(groups: Iterable[Iterable[Evidence]]) -> list[Evidence]:
    merged: list[Evidence] = []
    seen: set[str] = set()
    for group in groups:
        for item in group:
            if item.evidence_id in seen:
                continue
            seen.add(item.evidence_id)
            merged.append(item)
    return merged[:MAX_EVIDENCE_ITEMS_PER_FINDING]


def _physical_evidence(observations: Iterable[Observation]) -> list[Evidence]:
    return _evidence_bundle([observation.evidence for observation in observations])


def _min_confidence(*values: float | None) -> float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return round(min(present), 4)


def _make_finding(
    *,
    inspection_id: str,
    finding_type: FindingType,
    attribute: str,
    expected_value: str | None,
    observed_value: str | None,
    certainty: CertaintyStatus,
    severity: FindingSeverity,
    summary: str,
    evidence: list[Evidence],
    extraction_confidence: float | None = None,
) -> Finding:
    return Finding(
        inspection_id=inspection_id,
        finding_type=finding_type,
        attribute=attribute,
        expected_value=expected_value,
        observed_value=observed_value,
        certainty=certainty,
        severity=severity,
        extraction_confidence=extraction_confidence,
        requires_human_review=certainty != CertaintyStatus.VERIFIED,
        summary=summary,
        evidence=evidence,
    )


def _compare_model(
    inspection_id: str, expected: Observation, physical: list[Observation]
) -> list[Finding]:
    expected_model = expected.equipment.model_number
    if not expected_model:
        return []

    readable = _unique(observation.equipment.model_number for observation in physical)
    if not readable:
        return [
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.UNREADABLE_LABEL,
                attribute="model_number",
                expected_value=expected_model,
                observed_value=None,
                certainty=CertaintyStatus.UNCERTAIN,
                severity=FindingSeverity.WARNING,
                summary=(
                    f"No readable model number was found in the photographs; expected "
                    f"model '{expected_model}' remains unverified."
                ),
                evidence=_physical_evidence(physical),
                extraction_confidence=_min_confidence(
                    *(observation.extraction_confidence for observation in physical)
                ),
            )
        ]

    matched = [value for value in readable if _normalize(value) == _normalize(expected_model)]
    divergent = [value for value in readable if _normalize(value) != _normalize(expected_model)]
    findings: list[Finding] = []

    if matched:
        findings.append(
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.EXACT_MATCH,
                attribute="model_number",
                expected_value=expected_model,
                observed_value=matched[0],
                certainty=CertaintyStatus.VERIFIED,
                severity=FindingSeverity.INFO,
                summary=f"Observed nameplate model matches expected model '{expected_model}'.",
                evidence=_evidence_bundle([expected.evidence, _physical_evidence(physical)]),
                extraction_confidence=_min_confidence(
                    expected.extraction_confidence,
                    *(
                        observation.extraction_confidence
                        for observation in physical
                        if _normalize(observation.equipment.model_number)
                        == _normalize(expected_model)
                    ),
                ),
            )
        )
    if divergent:
        findings.append(
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.MODEL_MISMATCH,
                attribute="model_number",
                expected_value=expected_model,
                observed_value=", ".join(divergent),
                certainty=CertaintyStatus.MISMATCH,
                severity=FindingSeverity.CRITICAL,
                summary=(
                    f"Expected model '{expected_model}' but observed "
                    f"'{', '.join(divergent)}' on delivered equipment."
                ),
                evidence=_evidence_bundle([expected.evidence, _physical_evidence(physical)]),
                extraction_confidence=_min_confidence(
                    expected.extraction_confidence,
                    *(observation.extraction_confidence for observation in physical),
                ),
            )
        )
    return findings


def _compare_manufacturer(
    inspection_id: str, expected: Observation, physical: list[Observation]
) -> list[Finding]:
    expected_manufacturer = expected.equipment.manufacturer
    if not expected_manufacturer:
        return []

    readable = _unique(observation.equipment.manufacturer for observation in physical)
    if not readable:
        return [
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.UNCERTAIN_OBSERVATION,
                attribute="manufacturer",
                expected_value=expected_manufacturer,
                observed_value=None,
                certainty=CertaintyStatus.UNCERTAIN,
                severity=FindingSeverity.WARNING,
                summary=(
                    f"Manufacturer could not be read from the photographs; expected "
                    f"'{expected_manufacturer}' remains unverified."
                ),
                evidence=_physical_evidence(physical),
                extraction_confidence=_min_confidence(
                    *(observation.extraction_confidence for observation in physical)
                ),
            )
        ]

    matched = [
        value for value in readable if _normalize(value) == _normalize(expected_manufacturer)
    ]
    divergent = [
        value for value in readable if _normalize(value) != _normalize(expected_manufacturer)
    ]
    findings: list[Finding] = []

    if matched:
        findings.append(
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.EXACT_MATCH,
                attribute="manufacturer",
                expected_value=expected_manufacturer,
                observed_value=matched[0],
                certainty=CertaintyStatus.VERIFIED,
                severity=FindingSeverity.INFO,
                summary=f"Observed manufacturer matches expected '{expected_manufacturer}'.",
                evidence=_evidence_bundle([expected.evidence, _physical_evidence(physical)]),
                extraction_confidence=_min_confidence(
                    expected.extraction_confidence,
                    *(observation.extraction_confidence for observation in physical),
                ),
            )
        )
    if divergent:
        findings.append(
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.MANUFACTURER_MISMATCH,
                attribute="manufacturer",
                expected_value=expected_manufacturer,
                observed_value=", ".join(divergent),
                certainty=CertaintyStatus.MISMATCH,
                severity=FindingSeverity.WARNING,
                summary=(
                    f"Expected manufacturer '{expected_manufacturer}' but observed "
                    f"'{', '.join(divergent)}' on delivered equipment."
                ),
                evidence=_evidence_bundle([expected.evidence, _physical_evidence(physical)]),
                extraction_confidence=_min_confidence(
                    expected.extraction_confidence,
                    *(observation.extraction_confidence for observation in physical),
                ),
            )
        )
    return findings


def _compare_quantity(
    inspection_id: str, expected: Observation, physical: list[Observation]
) -> list[Finding]:
    expected_quantity = expected.equipment.quantity
    if expected_quantity is None:
        return []

    sufficient = [
        observation
        for observation in physical
        if observation.quantity_is_sufficiently_observable is True
    ]
    if not sufficient:
        partial_counts = _unique(
            str(observation.equipment.quantity)
            for observation in physical
            if observation.equipment.quantity is not None
        )
        detail = (
            f" Partial per-photograph counts ({', '.join(partial_counts)}) cannot be totalled "
            "without readable, distinct serial numbers."
            if partial_counts
            else ""
        )
        return [
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.INSUFFICIENT_VISUAL_EVIDENCE,
                attribute="quantity",
                expected_value=str(expected_quantity),
                observed_value=None,
                certainty=CertaintyStatus.UNCERTAIN,
                severity=FindingSeverity.WARNING,
                summary=(
                    "The photographs do not establish how many units were delivered; "
                    f"expected {expected_quantity} unit(s) remains unverified.{detail}"
                ),
                evidence=_physical_evidence(physical),
                extraction_confidence=_min_confidence(
                    *(observation.extraction_confidence for observation in physical)
                ),
            )
        ]

    serials = _unique(
        serial for observation in sufficient for serial in observation.observed_serial_numbers
    )
    if serials:
        observed_quantity = len(serials)
        method = "distinct readable serial numbers"
    else:
        observed_quantity = sum(observation.equipment.quantity or 0 for observation in sufficient)
        method = "per-photograph unit counts (duplicate units cannot be distinguished)"

    confidence = _min_confidence(
        expected.extraction_confidence,
        *(observation.extraction_confidence for observation in sufficient),
    )
    evidence = _evidence_bundle([expected.evidence, _physical_evidence(sufficient)])

    if observed_quantity == expected_quantity:
        return [
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.EXACT_MATCH,
                attribute="quantity",
                expected_value=str(expected_quantity),
                observed_value=str(observed_quantity),
                certainty=CertaintyStatus.VERIFIED,
                severity=FindingSeverity.INFO,
                summary=(
                    f"{observed_quantity} of {expected_quantity} unit(s) accounted for by {method}."
                ),
                evidence=evidence,
                extraction_confidence=confidence,
            )
        ]

    shortfall = observed_quantity < expected_quantity
    return [
        _make_finding(
            inspection_id=inspection_id,
            finding_type=FindingType.QUANTITY_MISMATCH,
            attribute="quantity",
            expected_value=str(expected_quantity),
            observed_value=str(observed_quantity),
            certainty=CertaintyStatus.MISMATCH,
            severity=FindingSeverity.CRITICAL if shortfall else FindingSeverity.WARNING,
            summary=(
                f"Expected {expected_quantity} unit(s) but {observed_quantity} unit(s) were "
                f"accounted for by {method}."
            ),
            evidence=evidence,
            extraction_confidence=confidence,
        )
    ]


def _compare_destination(
    inspection_id: str, expected: Observation, physical: list[Observation]
) -> list[Finding]:
    expected_destination = expected.equipment.destination
    if not expected_destination:
        return []

    readable = _unique(observation.equipment.destination for observation in physical)
    if not readable:
        # Destination is only reconciled when a photograph independently establishes it.
        return []

    if any(_normalize(value) == _normalize(expected_destination) for value in readable):
        return [
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.EXACT_MATCH,
                attribute="destination",
                expected_value=expected_destination,
                observed_value=readable[0],
                certainty=CertaintyStatus.VERIFIED,
                severity=FindingSeverity.INFO,
                summary=f"Observed destination matches expected '{expected_destination}'.",
                evidence=_evidence_bundle([expected.evidence, _physical_evidence(physical)]),
                extraction_confidence=_min_confidence(
                    expected.extraction_confidence,
                    *(observation.extraction_confidence for observation in physical),
                ),
            )
        ]

    return [
        _make_finding(
            inspection_id=inspection_id,
            finding_type=FindingType.DESTINATION_MISMATCH,
            attribute="destination",
            expected_value=expected_destination,
            observed_value=", ".join(readable),
            certainty=CertaintyStatus.MISMATCH,
            severity=FindingSeverity.WARNING,
            summary=(
                f"Expected destination '{expected_destination}' but observed "
                f"'{', '.join(readable)}' on the delivered labels."
            ),
            evidence=_evidence_bundle([expected.evidence, _physical_evidence(physical)]),
            extraction_confidence=_min_confidence(
                expected.extraction_confidence,
                *(observation.extraction_confidence for observation in physical),
            ),
        )
    ]


def _compare_condition(
    inspection_id: str, physical: list[Observation]
) -> list[Finding]:
    findings: list[Finding] = []

    damaged = [
        observation
        for observation in physical
        if observation.observed_condition
        in {ConditionStatus.DAMAGED_PACKAGING, ConditionStatus.DAMAGED_EQUIPMENT}
    ]
    if damaged:
        conditions = _unique(observation.observed_condition.value for observation in damaged)
        findings.append(
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.DAMAGED_PACKAGING,
                attribute="condition",
                expected_value="intact",
                observed_value=", ".join(conditions),
                certainty=CertaintyStatus.PROBABLE,
                severity=FindingSeverity.WARNING,
                summary=(
                    "Visible damage was reported in the uploaded photographs "
                    f"({', '.join(conditions)}); physical inspection is required."
                ),
                evidence=_physical_evidence(damaged),
                extraction_confidence=_min_confidence(
                    *(observation.extraction_confidence for observation in damaged)
                ),
            )
        )

    unreadable = [
        observation
        for observation in physical
        if observation.observed_condition == ConditionStatus.UNREADABLE_LABEL
    ]
    if unreadable:
        findings.append(
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.UNREADABLE_LABEL,
                attribute="label_condition",
                expected_value="legible equipment label",
                observed_value=ConditionStatus.UNREADABLE_LABEL.value,
                certainty=CertaintyStatus.UNCERTAIN,
                severity=FindingSeverity.WARNING,
                summary="At least one photograph shows an unreadable equipment label.",
                evidence=_physical_evidence(unreadable),
                extraction_confidence=_min_confidence(
                    *(observation.extraction_confidence for observation in unreadable)
                ),
            )
        )

    return findings


def _compare_physical(
    inspection_id: str, expected: Observation, physical: list[Observation]
) -> list[Finding]:
    if not physical:
        return [
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.INSUFFICIENT_VISUAL_EVIDENCE,
                attribute="photograph",
                expected_value="Site photograph",
                observed_value=None,
                certainty=CertaintyStatus.MISSING_EVIDENCE,
                severity=FindingSeverity.WARNING,
                summary=(
                    "No site photographs were provided; the physical delivery could not be "
                    "verified."
                ),
                evidence=[],
            )
        ]

    findings: list[Finding] = []
    findings.extend(_compare_model(inspection_id, expected, physical))
    findings.extend(_compare_manufacturer(inspection_id, expected, physical))
    findings.extend(_compare_quantity(inspection_id, expected, physical))
    findings.extend(_compare_destination(inspection_id, expected, physical))
    findings.extend(_compare_condition(inspection_id, physical))
    return findings


def _compare_documents(
    inspection_id: str, expected: Observation, delivery_records: list[Observation]
) -> list[Finding]:
    if not delivery_records:
        return []

    expected_identity = _identity(expected.equipment)
    matches = [
        record
        for record in delivery_records
        if expected_identity is not None and _identity(record.equipment) == expected_identity
    ]
    if not matches and len(delivery_records) == 1:
        matches = delivery_records
    if not matches:
        return []

    findings: list[Finding] = []
    expected_equipment = expected.equipment

    for record in matches:
        delivery_equipment = record.equipment
        evidence = _evidence_bundle([expected.evidence, record.evidence])

        comparisons: list[tuple[str, object, object, FindingSeverity]] = [
            ("quantity", expected_equipment.quantity, delivery_equipment.quantity,
             FindingSeverity.CRITICAL),
            ("model_number", expected_equipment.model_number,
             delivery_equipment.model_number, FindingSeverity.CRITICAL),
            ("manufacturer", expected_equipment.manufacturer,
             delivery_equipment.manufacturer, FindingSeverity.WARNING),
            ("destination", expected_equipment.destination,
             delivery_equipment.destination, FindingSeverity.WARNING),
        ]

        for attribute, expected_value, delivery_value, severity in comparisons:
            if expected_value is None or delivery_value is None:
                continue
            if isinstance(expected_value, int) and isinstance(delivery_value, int):
                agree = expected_value == delivery_value
            else:
                agree = _normalize(str(expected_value)) == _normalize(str(delivery_value))
            if agree:
                continue
            findings.append(
                _make_finding(
                    inspection_id=inspection_id,
                    finding_type=FindingType.CONFLICTING_DOCUMENTS,
                    attribute=attribute,
                    expected_value=str(expected_value),
                    observed_value=str(delivery_value),
                    certainty=CertaintyStatus.CONFLICTING_EVIDENCE,
                    severity=severity,
                    summary=(
                        f"Project documents disagree on {attribute}: expected record states "
                        f"'{expected_value}' while the delivery record states "
                        f"'{delivery_value}'. Human resolution is required."
                    ),
                    evidence=evidence,
                    extraction_confidence=_min_confidence(
                        expected.extraction_confidence, record.extraction_confidence
                    ),
                )
            )

    return findings


def _dedupe_expected(observations: list[Observation]) -> list[Observation]:
    seen: set[str] = set()
    unique: list[Observation] = []
    for observation in observations:
        key = _identity(observation.equipment) or observation.observation_id
        if key in seen:
            continue
        seen.add(key)
        unique.append(observation)
    return unique


def _attributable_physical(
    expected: Equipment, physical: list[Observation], multiple_expected: bool
) -> list[Observation]:
    if not multiple_expected:
        return physical

    expected_model = _normalize(expected.model_number)
    return [
        observation
        for observation in physical
        if _normalize(observation.equipment.model_number) == expected_model
        and expected_model
    ]


def reconcile_observations(
    inspection_id: str, observations: list[Observation]
) -> ReconciliationResult:
    """Reconcile expected records against physical observations and delivery records."""
    expected_records = _dedupe_expected(
        [
            observation
            for observation in observations
            if observation.observation_role == ObservationRole.EXPECTED_RECORD
        ]
    )
    delivery_records = [
        observation
        for observation in observations
        if observation.observation_role == ObservationRole.DELIVERY_RECORD
    ]
    physical = [
        observation
        for observation in observations
        if observation.observation_role == ObservationRole.PHYSICAL_OBSERVATION
    ]

    findings: list[Finding] = []

    if not expected_records:
        findings.append(
            _make_finding(
                inspection_id=inspection_id,
                finding_type=FindingType.MISSING_EVIDENCE,
                attribute="expected_record",
                expected_value="Purchase order or equipment specification",
                observed_value=None,
                certainty=CertaintyStatus.MISSING_EVIDENCE,
                severity=FindingSeverity.WARNING,
                summary=(
                    "No expected equipment record was provided; the delivery cannot be "
                    "reconciled against a digital baseline."
                ),
                evidence=[],
            )
        )

    multiple_expected = len(expected_records) > 1
    for expected in expected_records:
        attributable = _attributable_physical(
            expected.equipment, physical, multiple_expected
        )
        findings.extend(_compare_documents(inspection_id, expected, delivery_records))
        findings.extend(_compare_physical(inspection_id, expected, attributable))

    return ReconciliationResult(
        inspection_id=inspection_id,
        findings=findings,
        summary=InspectionSummary.from_findings(findings),
    )
