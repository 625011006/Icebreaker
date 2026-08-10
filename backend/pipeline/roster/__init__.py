"""Roster stage: build the canonical list of UCI faculty with official emails.

This is the anchor for the whole pipeline. Name + email + department come from
here; research content is joined on later from OpenAlex, keyed on name +
department. A wrong email means a student's outreach bounces, so this stage
optimizes for correctness over coverage.

UCI is decentralized — each school runs its own site on its own stack, and
there is no UCI-wide roster endpoint. Hence the per-portal adapter pattern.

Workflow for adding a school:
    python -m backend.pipeline.roster.probe https://<school>.uci.edu
    # write adapters/<school>.py, register it in adapters/__init__.py
    python -m backend.pipeline.roster.build --only <school> --dry-run
"""
