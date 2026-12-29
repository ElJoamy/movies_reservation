# Tasks

## Done in 1.0

- [x] Every requirement of [PRD.md](PRD.md)
- [x] Alembic, with conversion of the first schema
- [x] OpenAPI, documentation pages and Arazzo workflows
- [x] Limits per client address and body size, request log and checks of deployed settings
- [x] Unit and integration tests, with concurrency and migrations
- [x] Acceptance tests of each requirement, in `tests/integration/test_requirements.py`
- [x] Dockerfile, Compose and CI definitions

## To verify

- [ ] Build the image and start Compose. Their files were checked without Docker
- [ ] First CI run on GitHub
- [ ] Migration with a copy of real data, if there is any

- [ ] Update Pillow when a release fixes CVE-2026-137940

## Ideas

Not planned. Each one needs a decision in the PRD first.

- Hold seats for some minutes while the user pays
- Payments and refunds
- Confirmation messages and password recovery by email
- Public billboard without a session
- Poster uploads, and files in object storage
- Deactivate accounts from the API
