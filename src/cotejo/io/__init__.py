"""Entrada y salida de datos."""

from __future__ import annotations

from .cache import RecordCache, fingerprint_of
from .profiling import ColumnProfile, profile_column, profile_table, suggest_profile
from .readers import ReadError, Table, read_csv, read_excel, read_table, sniff_dialect
from .writers import write_groups, write_matches, write_pairs, write_summary

__all__ = [
    "Table",
    "RecordCache",
    "fingerprint_of",
    "read_table",
    "read_csv",
    "read_excel",
    "sniff_dialect",
    "ReadError",
    "write_pairs",
    "write_groups",
    "write_matches",
    "write_summary",
    "ColumnProfile",
    "profile_column",
    "profile_table",
    "suggest_profile",
]
