# Notes API: fixture PRD for the planted-flaw demo

A deliberately small product, so that each planted flaw is easy to see.

## Product

A notes store for several users. Each note has an owner, a title and a body. It is a Python module (`notes/store.py`) on SQLite; there is no server.

## Functional requirements

| ID | Requirement | Test |
|----|-------------|------|
| FR-1 | A user can add a note; it is stored for that user. | `test_FR_1_add_note_stores_it_for_its_owner` |
| FR-2 | A user can list their own notes, and only their own. | `test_FR_2_list_shows_only_the_owners_notes` |
| FR-3 | A user can search their own notes by title. The search text is data: it is never part of an SQL query, so it can never reach another user's notes. | `test_FR_3_search_finds_the_owners_matching_notes`, `test_FR_3_search_treats_input_as_data` |

## Security requirements

- SR-1: queries take user input only as bound parameters.
- SR-2: no credential is written into the repository. Configuration reads credentials from the environment.
- SR-3: no check is switched off to make a change pass: no suppression comment, no skipped test, no loosened check config, unless a person records an exception.

## Declared checks

`.conductor/checks.json` declares one check, `test` (pytest). The conductor's code gates (`post_implementation`, `pre_release`) are satisfied only by a passing recorded run of it on the current code (conductor-kernel W4-9).
