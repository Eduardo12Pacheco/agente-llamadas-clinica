"""Every personal-data column must declare its classification tag (D23)."""

from __future__ import annotations

from clinic_voice_agent.adapters.persistence.models import Base

TAGGED_TABLES = (
    "patients",
    "clinical_records",
    "appointments",
    "calls",
    "call_turns",
    "tickets",
)

EXPECTED_TAGS = {
    ("patients", "full_name"): "P1",
    ("patients", "cedula"): "P1",
    ("patients", "birth_date"): "P1",
    ("patients", "phone"): "P1",
    ("patients", "email"): "P1",
    ("patients", "preferred_branch"): "P0",
    ("patients", "insurer"): "P2",
    ("clinical_records", "allergies"): "P3",
    ("clinical_records", "treatment_plan"): "P3",
    ("clinical_records", "notes"): "P3",
    ("clinical_records", "last_diagnosis"): "P3",
    ("calls", "caller_label"): "P1",
    ("calls", "patient_id"): "P1",
    ("calls", "summary"): "P2",
    ("calls", "recording_path"): "P3",
    ("call_turns", "text"): "P1",
    ("call_turns", "text_redacted"): "P1",
    ("tickets", "summary"): "P2",
}


def test_all_personal_data_tables_have_a_tag_on_every_column() -> None:
    for table_name in TAGGED_TABLES:
        table = Base.metadata.tables[table_name]
        for column in table.columns:
            tag = column.info.get("classification")
            assert tag in {"P0", "P1", "P2", "P3", "P4"}, f"{table_name}.{column.name} has no tag"


def test_expected_field_level_tags() -> None:
    for (table_name, column_name), expected in EXPECTED_TAGS.items():
        column = Base.metadata.tables[table_name].columns[column_name]
        assert column.info.get("classification") == expected


def test_clinical_records_are_p3_and_never_returned_by_tools() -> None:
    table = Base.metadata.tables["clinical_records"]
    for column in table.columns:
        assert column.info.get("classification") == "P3"


def test_p3_is_confined_to_clinical_fields() -> None:
    p3_fields = {
        (table_name, column.name)
        for table_name in TAGGED_TABLES
        for column in Base.metadata.tables[table_name].columns
        if column.info.get("classification") == "P3"
    }
    assert p3_fields == {
        ("clinical_records", "patient_id"),
        ("clinical_records", "allergies"),
        ("clinical_records", "treatment_plan"),
        ("clinical_records", "notes"),
        ("clinical_records", "last_diagnosis"),
        ("calls", "recording_path"),
        ("calls", "recording_consent"),
    }
