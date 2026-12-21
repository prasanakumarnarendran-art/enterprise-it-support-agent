import subprocess
import sys
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app import approvals
from app.tickets import Draft, preview


def test_resume_after_process_exit():
    owner = uuid4()
    # The first worker exits entirely, leaving only the SQLite checkpoint.
    subprocess.run(
        [sys.executable, "-c", """
import sys
from pathlib import Path
from uuid import UUID
from app import approvals
from app.tickets import Draft, preview
approvals.STORE = Path(sys.argv[1])
preview(UUID(sys.argv[2]), Draft(description="VPN needs attention"))
""", str(approvals.STORE), str(owner)],
        cwd=approvals.ROOT, check=True, timeout=60,
    )
    assert approvals.pending(uuid4()) == []
    [item] = approvals.pending(owner)
    assert item["description"] == "VPN needs attention"
    with approvals.storage() as (_, graph):
        state = graph.get_state(approvals.config(item["request_id"]))
        assert state.interrupts[0].value == item
    with approvals.resume(owner, item["request_id"], "approve") as recovered:
        assert recovered == item
    assert approvals.pending(owner) == []


def test_failed_commit_retries_only_original_choice():
    owner = uuid4()
    item = preview(owner, Draft(description="VPN issue"))
    with pytest.raises(OSError):
        with approvals.resume(owner, item.request_id, "approve"):
            raise OSError("Simulated commit failure")
    with pytest.raises(HTTPException) as error:
        with approvals.resume(owner, item.request_id, "decline"):
            pytest.fail("Cannot reverse a recorded decision")
    assert error.value.status_code == 409
    with approvals.resume(owner, item.request_id, "approve") as recovered:
        assert recovered["description"] == item.description
    assert approvals.pending(owner) == []
