"""Grouping of the scanned pages into documents (stage 'ordnen' of 'papierkram scan lauf').

ScanPlan (scan/stapel.json) is the one data model everything after the grouping works on: documents
(ordered page hashes), separators, page dispositions, manual decisions. PageAccounting gives every page
place exactly one final status; ChunkLabels derives the chunk (Bereich) of each document; Grouper builds
the plan from the page records (local proposal, model windows across feed boundaries, clarification with
images); PlanEditor holds the manual fix operations. With --batch the windows and clarifications go
through the Message Batches API, one window per pile and round (GroupingCall, GroupingBatchWait)."""
