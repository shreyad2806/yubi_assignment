"""CSV parser validation for the evaluator quickstart."""

import pytest

from app.api.v1.endpoints.demo_import import parse_demo_csv


HEADER = "external_call_id,started_at,direction,duration_seconds,speaker,text,start_offset_ms,end_offset_ms\n"


def test_parse_valid_csv():
    rows = parse_demo_csv(HEADER + 'sample-1,2026-12-01T10:00:00Z,inbound,10,agent,"I am an AI assistant",0,5000\n')
    assert len(rows) == 1
    assert rows[0]["external_call_id"] == "sample-1"


def test_rejects_missing_columns():
    with pytest.raises(ValueError, match="Missing required CSV columns"):
        parse_demo_csv("external_call_id,text\na,b\n")


def test_rejects_duplicate_external_call_ids():
    csv = HEADER + 'sample-1,2026-12-01T10:00:00Z,inbound,10,agent,hello,0,1000\nsample-1,2026-12-01T10:01:00Z,inbound,10,agent,hello,0,1000\n'
    with pytest.raises(ValueError, match="duplicate external_call_id"):
        parse_demo_csv(csv)


def test_rejects_empty_csv():
    with pytest.raises(ValueError, match="no call records"):
        parse_demo_csv(HEADER)
