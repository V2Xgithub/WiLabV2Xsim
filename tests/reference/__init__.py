"""An implementation of the candidate set S_A written from TS 38.214 alone, for the differential test.

``ts38214_candidates`` was written by an OpenAI Codex session on 2 December 2026 from TS 38.214
V16.17.0 Sec. 8.1.4, 8.1.5 and 8.1.7, without access to the simulator, its tests or its wiki
(``README.md`` gives its interface and how it reads the standard). A second session wrote
``departures`` and ``tests/test_reference_candidate_set.py``, which compare it with
``wilabv2xsim.nr.mode2.candidate_set``. The comparison found six differences at the edges of the
procedure that no text declared; they were aligned with the standard on 4 December 2026.
"""
