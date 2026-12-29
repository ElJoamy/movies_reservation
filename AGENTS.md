# Agent guide

## Sources of truth

When two sources disagree, the first one wins:

1. `docs/PRD.md`: what the product must do.
2. Code and tests: what it does.
3. `docs/ARCHITECTURE.md` and `docs/DATA_MODEL.md`: how and why.
4. `docs/RULES.md`: rules for every change.

Do not describe proposed behavior as implemented, or a check as passed if you did
not run it.

## Commands

| Purpose | Command |
|---|---|
| Install | `uv sync` |
| Create `.env` and the database | `uv run python scripts/setup_local.py` |
| Unit tests, without MySQL | `uv run pytest tests/unit` |
| All tests | `uv run pytest --cov` |
| Lint and format | `uv run ruff check --fix . && uv run ruff format .` |
| Types | `uv run mypy` |
| New migration | `uv run alembic revision --autogenerate --rev-id 0008 -m "<change>"` |
| Models and migrations agree | `uv run alembic check` |
| Run | `uv run python -m src.app` |
| Run and reload on changes | `uv run uvicorn src.app:app --reload` |

Before finishing, run lint, format, types and all the tests. The integration tests
empty `<DB_NAME>_test` and never use `DB_NAME` itself.

## Where things go

`route → schema → service → repository → MySQL`

- **Route:** one file per endpoint, `src/routes/api/v1/<feature>/<action>.py`
  such as `create_genre.py`, imported in the `__init__.py` of the feature. No rules or
  queries.
- **Service:** functions in `src/services/<feature>/<name>_service.py` that receive
  `db`. Rules, locks and `commit`. Raises errors from `src/utils/errors.py`.
- **Repository:** functions in `src/repositories/<entity>_repository.py`. Queries only,
  never commits.
- **Model:** `src/models/<area>_models.py`, with the enums of its columns. The area is
  `user`, `cinema` or `reservation`, and its tables start with it.
- **Operator command:** `src/cli.py`.
- **Settings:** a typed field with description and limits in the class of its area, in
  `src/config/settings.py`, and its line in `.env.example`. Read it through the cached
  getter of the class; never use `os.environ` in the application.
- **Log:** `logger = setup_logger(__name__, get_log_settings())`, which adds the format,
  the file and the request ID. Only for security, lifecycle and failures.

## Easy to break

- **Overbooking.** Every reservation write locks its showtime first. Do not remove the
  lock or `uq_reservation_seats_holder`: each one covers a different failure.
- **Lock order.** Movie, auditorium, showtime, reservation. Another order can cause
  deadlocks.
- **Relationships** use `lazy="raise"`. Load what you need in the repository.
- **Time.** Use `utc_now()`; models reject datetimes without timezone. A calendar day
  belongs to `CINEMA_TIMEZONE`: use `day_bounds()`.
- **Money** is `Decimal`, never `float`.
- **PyMySQL** stays below 1.2 while aiomysql uses a function that 1.2 removed. Without
  the limit, binary columns fail.

## An endpoint change includes

1. Summary, description, field descriptions and `error_responses(...)`.
2. Its examples in `src/schemas/<module>/requests_examples.py` and
   `responses_examples.py`, declared in the endpoint. One per situation that a client must
   handle: several rows, none, null values.
3. A place in an Arazzo workflow of `src/schemas/docs/arazzo/`. A workflow is a situation
   from beginning to end ("How to ..."), not one function.
4. `docs/API.md`.
5. Tests for success, permissions and each error.

The tests in `tests/unit/test_contract.py` check most of the first four points.

## Limits

- Never commit `.env`, credentials or real personal data.
- Do not edit a migration that is already in `main`; add another one.
- Do not commit, push or run migrations on a shared database unless asked.
