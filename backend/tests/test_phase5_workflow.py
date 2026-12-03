"""Phase 5 tests for SQLite persistence and the inspection workflow endpoints."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage

from app.api.deps import clear_database_cache, provide_ocr_backend
from app.core.config import Settings, get_settings
from app.main import create_app
from app.repositories.database import Database
from app.repositories.inspections import InspectionRepository
from app.schemas import InspectionStatus
from app.services.documents.ocr import OCRResult
from app.services.storage import FileStorage, UnsafeStorageKeyError


class SequencedOCR:
    """Return successive label texts so multi-photo inspections are deterministic."""

    def __init__(self, texts: list[str]) -> None:
        self._texts = list(texts)
        self._index = 0

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        assert image_bytes
        text = self._texts[min(self._index, len(self._texts) - 1)] if self._texts else ""
        self._index += 1
        return OCRResult(text=text, confidence=0.88)


@pytest.fixture(autouse=True)
def _dispose_engines() -> None:
    yield
    clear_database_cache()


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        ai_provider="mock",
        database_url=f"sqlite:///{tmp_path / 'sitesentry.db'}",
        storage_dir=str(tmp_path / "storage"),
    )


def _client_from(settings: Settings, ocr_texts: list[str] | None = None) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    if ocr_texts is not None:
        # One shared backend so successive uploads advance through the texts.
        backend = SequencedOCR(ocr_texts)
        app.dependency_overrides[provide_ocr_backend] = lambda: backend
    return TestClient(app)


def _client(tmp_path: Path, ocr_texts: list[str] | None = None) -> tuple[TestClient, Settings]:
    settings = _settings(tmp_path)
    return _client_from(settings, ocr_texts), settings


def _create_project(client: TestClient, code: str = "DC-A01") -> dict:
    response = client.post(
        "/api/projects",
        json={
            "name": "Data Center Campus A",
            "code": code,
            "site_location": "Building A, North Zone",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_inspection(client: TestClient, project_id: str) -> dict:
    response = client.post(
        "/api/inspections",
        json={
            "project_id": project_id,
            "title": "PO-001 Switchgear Delivery Verification",
            "purchase_order_ref": "PO-001",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@lru_cache(maxsize=4)
def _purchase_order_pdf(quantity: int = 10) -> bytes:
    """Build the PO once per quantity so duplicate-upload checks see identical bytes."""
    doc = fitz.open()
    try:
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            (
                "PURCHASE ORDER\n"
                "Purchase Order: PO-001\n"
                "Manufacturer: Example Electric\n"
                "Model Number: SWG-480-A\n"
                f"Quantity: {quantity} units\n"
                "Destination: Building A, Floor 3\n"
            ),
            fontsize=11,
        )
        return doc.tobytes()
    finally:
        doc.close()


def _photograph_bytes(index: int = 0) -> bytes:
    buffer = BytesIO()
    PILImage.new("RGB", (1200, 800), color=(200 - index * 5, 200, 200)).save(
        buffer, format="JPEG"
    )
    return buffer.getvalue()


def _label_text(start: int, count: int = 3) -> str:
    serials = "\n".join(f"S/N: SN-{number:03d}" for number in range(start, start + count))
    return f"MFR: Example Electric\nMODEL NO: SWG-480-A\n{serials}\n"


def _upload_purchase_order(client: TestClient, inspection_id: str) -> dict:
    response = client.post(
        f"/api/inspections/{inspection_id}/documents",
        data={"source_type": "purchase_order"},
        files={"file": ("PO-001.pdf", _purchase_order_pdf(), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _upload_photographs(client: TestClient, inspection_id: str, starts: tuple[int, ...]) -> None:
    for index, start in enumerate(starts):
        response = client.post(
            f"/api/inspections/{inspection_id}/photographs",
            data={"location_hint": f"Loading Bay {index + 1}"},
            files={
                "file": (
                    f"delivery_{index + 1}.jpg",
                    _photograph_bytes(index),
                    "image/jpeg",
                )
            },
        )
        assert response.status_code == 201, response.text


def test_project_creation_listing_and_duplicate_codes(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)

    project = _create_project(client)
    assert project["project_id"].startswith("proj_")
    # Codes are normalized to uppercase because uniqueness is case-insensitive.
    assert project["code"] == "DC-A01"

    listed = client.get("/api/projects").json()
    assert [item["project_id"] for item in listed] == [project["project_id"]]
    assert client.get(f"/api/projects/{project['project_id']}").status_code == 200
    assert client.get("/api/projects/proj_missing").status_code == 404

    duplicate = client.post("/api/projects", json={"name": "Other", "code": "DC-A01"})
    assert duplicate.status_code == 409


def test_inspection_requires_existing_project(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)

    missing = client.post(
        "/api/inspections", json={"project_id": "proj_missing", "title": "Missing"}
    )
    assert missing.status_code == 404

    project = _create_project(client)
    inspection = _create_inspection(client, project["project_id"])
    assert inspection["status"] == "created"

    detail = client.get(f"/api/inspections/{inspection['inspection_id']}").json()
    assert detail["inspection"]["document_ids"] == []
    assert detail["documents"] == []
    assert detail["summary"]["total_findings"] == 0

    listed = client.get(
        "/api/inspections", params={"project_id": project["project_id"]}
    ).json()
    assert [item["inspection_id"] for item in listed] == [inspection["inspection_id"]]

    global_list = client.get("/api/inspections").json()
    assert [item["inspection_id"] for item in global_list] == [inspection["inspection_id"]]


def test_document_upload_persists_artifact_observations_and_file(tmp_path: Path) -> None:
    client, settings = _client(tmp_path)
    project = _create_project(client)
    inspection = _create_inspection(client, project["project_id"])
    inspection_id = inspection["inspection_id"]

    uploaded = _upload_purchase_order(client, inspection_id)
    observation = uploaded["observations"][0]
    assert observation["equipment"]["model_number"] == "SWG-480-A"
    assert observation["equipment"]["quantity"] == 10
    assert observation["evidence"][0]["page_number"] == 1

    detail = client.get(f"/api/inspections/{inspection_id}").json()
    assert detail["inspection"]["document_ids"] == [uploaded["document"]["document_id"]]
    assert detail["inspection"]["status"] == "pending"
    assert len(detail["inspection"]["observations"]) == 1

    stored = Path(settings.storage_dir) / uploaded["document"]["storage_key"]
    assert stored.is_file()
    assert stored.read_bytes() == _purchase_order_pdf()

    duplicate = client.post(
        f"/api/inspections/{inspection_id}/documents",
        data={"source_type": "purchase_order"},
        files={"file": ("PO-001.pdf", _purchase_order_pdf(), "application/pdf")},
    )
    assert duplicate.status_code == 409
    assert len(client.get(f"/api/inspections/{inspection_id}").json()["documents"]) == 1


def test_upload_validation_rejects_unsupported_types(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)
    project = _create_project(client)
    inspection_id = _create_inspection(client, project["project_id"])["inspection_id"]

    unsupported = client.post(
        f"/api/inspections/{inspection_id}/documents",
        data={"source_type": "purchase_order"},
        files={"file": ("script.exe", b"MZ...", "application/x-msdownload")},
    )
    assert unsupported.status_code == 415

    wrong_role = client.post(
        f"/api/inspections/{inspection_id}/documents",
        data={"source_type": "photograph"},
        files={"file": ("PO.pdf", _purchase_order_pdf(), "application/pdf")},
    )
    assert wrong_role.status_code == 422

    not_a_photo = client.post(
        f"/api/inspections/{inspection_id}/photographs",
        files={"file": ("PO.pdf", _purchase_order_pdf(), "application/pdf")},
    )
    assert not_a_photo.status_code == 415

    corrupt = client.post(
        f"/api/inspections/{inspection_id}/photographs",
        files={"file": ("broken.jpg", b"not-an-image", "image/jpeg")},
    )
    assert corrupt.status_code == 400


def test_photograph_upload_persists_image_and_evidence(tmp_path: Path) -> None:
    client, settings = _client(tmp_path, ocr_texts=[_label_text(1)])
    project = _create_project(client)
    inspection_id = _create_inspection(client, project["project_id"])["inspection_id"]

    response = client.post(
        f"/api/inspections/{inspection_id}/photographs",
        data={"location_hint": "Loading Bay 2"},
        files={"file": ("delivery_1.jpg", _photograph_bytes(), "image/jpeg")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["image"]["analysis_status"] == "processed"
    assert body["observation"]["equipment"]["model_number"] == "SWG-480-A"
    assert body["observation"]["evidence"][-1]["source_type"] == "photograph"

    detail = client.get(f"/api/inspections/{inspection_id}").json()
    assert detail["inspection"]["image_ids"] == [body["image"]["image_id"]]
    assert detail["images"][0]["location_hint"] == "Loading Bay 2"
    stored = Path(settings.storage_dir) / body["image"]["storage_key"]
    assert stored.is_file()


def test_analyze_report_and_review_workflow(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, ocr_texts=[_label_text(1), _label_text(4), _label_text(7)])
    project = _create_project(client)
    inspection_id = _create_inspection(client, project["project_id"])["inspection_id"]

    _upload_purchase_order(client, inspection_id)
    _upload_photographs(client, inspection_id, starts=(1, 4, 7))

    report = client.post(f"/api/inspections/{inspection_id}/analyze")
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["status"] == "needs_review"
    assert body["summary"]["mismatch_count"] == 1

    quantity_finding = next(
        finding
        for finding in body["findings"]
        if finding["finding_type"] == "quantity_mismatch"
    )
    assert quantity_finding["expected_value"] == "10"
    assert quantity_finding["observed_value"] == "9"
    assert quantity_finding["requires_human_review"] is True

    stored_report = client.get(f"/api/inspections/{inspection_id}/report").json()
    assert len(stored_report["findings"]) == len(body["findings"])
    assert stored_report["summary"]["mismatch_count"] == 1

    review = client.post(
        f"/api/inspections/{inspection_id}/review",
        json={
            "finding_id": quantity_finding["finding_id"],
            "reviewer_id": "eng_wh_01",
            "decision": "approved",
            "rationale": "Physical recount confirmed nine units in Bay 2.",
        },
    )
    assert review.status_code == 201, review.text

    final = client.get(f"/api/inspections/{inspection_id}").json()
    assert final["inspection"]["status"] == "completed"
    assert len(final["inspection"]["reviews"]) == 1

    final_report = client.get(f"/api/inspections/{inspection_id}/report").json()
    assert final_report["status"] == "completed"


def test_report_before_analysis_is_empty_but_available(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)
    project = _create_project(client)
    inspection_id = _create_inspection(client, project["project_id"])["inspection_id"]

    report = client.get(f"/api/inspections/{inspection_id}/report")
    assert report.status_code == 200
    assert report.json()["findings"] == []
    assert report.json()["summary"]["total_findings"] == 0


def test_review_validation_and_unknown_finding(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, ocr_texts=[_label_text(1)])
    project = _create_project(client)
    inspection_id = _create_inspection(client, project["project_id"])["inspection_id"]
    _upload_purchase_order(client, inspection_id)
    _upload_photographs(client, inspection_id, starts=(1,))

    report = client.post(f"/api/inspections/{inspection_id}/analyze").json()
    finding = next(
        item for item in report["findings"] if item["requires_human_review"]
    )

    rejected_without_rationale = client.post(
        f"/api/inspections/{inspection_id}/review",
        json={
            "finding_id": finding["finding_id"],
            "reviewer_id": "eng_wh_01",
            "decision": "rejected",
        },
    )
    assert rejected_without_rationale.status_code == 422

    unknown = client.post(
        f"/api/inspections/{inspection_id}/review",
        json={
            "finding_id": "fnd_missing",
            "reviewer_id": "eng_wh_01",
            "decision": "approved",
        },
    )
    assert unknown.status_code == 404


def test_analysis_is_idempotent_and_retryable_after_failure(tmp_path: Path) -> None:
    client, settings = _client(tmp_path, ocr_texts=[_label_text(1)])
    project = _create_project(client)
    inspection_id = _create_inspection(client, project["project_id"])["inspection_id"]
    _upload_purchase_order(client, inspection_id)
    _upload_photographs(client, inspection_id, starts=(1,))

    first = client.post(f"/api/inspections/{inspection_id}/analyze")
    assert first.status_code == 200
    second = client.post(f"/api/inspections/{inspection_id}/analyze")
    assert second.status_code == 200
    assert len(second.json()["findings"]) == len(first.json()["findings"])

    # Simulate an interrupted run that left the inspection in 'failed'.
    database = Database(settings.database_url)
    database.ensure_schema()
    with database.session() as session:
        InspectionRepository(session).set_status(
            inspection_id,
            InspectionStatus.FAILED,
            error_message="Analysis failed: simulated crash",
        )
    database.dispose()

    retried = client.post(f"/api/inspections/{inspection_id}/analyze")
    assert retried.status_code == 200
    assert retried.json()["status"] in {"needs_review", "completed"}


def test_inspection_and_report_survive_backend_restart(tmp_path: Path) -> None:
    client, settings = _client(tmp_path, ocr_texts=[_label_text(1)])
    project = _create_project(client)
    inspection_id = _create_inspection(client, project["project_id"])["inspection_id"]
    _upload_purchase_order(client, inspection_id)
    _upload_photographs(client, inspection_id, starts=(1,))
    analyzed = client.post(f"/api/inspections/{inspection_id}/analyze").json()

    # Drop every cached engine and start a fresh app against the same database file.
    clear_database_cache()
    restarted = _client_from(settings)

    detail = restarted.get(f"/api/inspections/{inspection_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["inspection"]["observations"]) == 2
    assert len(body["inspection"]["findings"]) == len(analyzed["findings"])
    assert body["documents"][0]["filename"] == "PO-001.pdf"
    assert body["images"][0]["filename"] == "delivery_1.jpg"

    report = restarted.get(f"/api/inspections/{inspection_id}/report")
    assert report.status_code == 200
    assert report.json()["summary"] == analyzed["summary"]


def test_file_storage_rejects_traversal(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path)

    with pytest.raises(UnsafeStorageKeyError):
        storage.resolve("../escape.txt")
    with pytest.raises(UnsafeStorageKeyError):
        storage.resolve("/etc/passwd")

    path = storage.save_bytes("projects/proj_1/docs/PO-001.pdf", b"data")
    assert path.is_file()
    assert storage.read_bytes("projects/proj_1/docs/PO-001.pdf") == b"data"
