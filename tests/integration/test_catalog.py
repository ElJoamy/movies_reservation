import pytest

from tests.conftest import Catalog, Client, assert_error, in_hours, movie_body


async def test_genre_lifecycle(admin: Client) -> None:
    genre = await admin.data("POST", "/genres", json={"name": " Horror "})
    path = f"/genres/{genre['id']}"

    assert genre["name"] == "Horror"
    assert_error(
        await admin.call("POST", "/genres", json={"name": "horror"}),
        409,
        "genre_exists",
    )
    assert (await admin.data("PUT", path, json={"name": "Terror"}))["name"] == "Terror"
    assert (await admin.call("DELETE", path)).status_code == 204
    assert await admin.data("GET", "/genres") == []
    assert_error(await admin.call("DELETE", path), 404, "genre_not_found")
    assert_error(
        await admin.call("PUT", path, json={"name": "Other"}), 404, "genre_not_found"
    )


async def test_genre_rename_rejects_used_name(admin: Client, catalog: Catalog) -> None:
    await admin.data("POST", "/genres", json={"name": "Comedy"})

    response = await admin.call(
        "PUT", f"/genres/{catalog.genre_id}", json={"name": "Comedy"}
    )

    assert_error(response, 409, "genre_exists")


async def test_genre_in_use_cannot_be_deleted(catalog: Catalog) -> None:
    response = await catalog.admin.call("DELETE", f"/genres/{catalog.genre_id}")

    assert_error(response, 409, "genre_in_use")


async def test_movie_create_with_poster_and_genres(
    admin: Client, catalog: Catalog
) -> None:
    other = await admin.data("POST", "/genres", json={"name": "Adventure"})

    movie = await admin.data(
        "POST",
        "/movies",
        json={
            "title": "Orbit",
            "description": "Space",
            "duration_minutes": 90,
            "poster_url": "https://images.example.com/orbit.jpg",
            "genre_ids": [catalog.genre_id, other["id"], other["id"]],
        },
    )

    assert movie["poster_url"] == "https://images.example.com/orbit.jpg"
    assert [genre["name"] for genre in movie["genres"]] == ["Adventure", "Drama"]
    assert await admin.data("GET", f"/movies/{movie['id']}") == movie


@pytest.mark.parametrize(
    "changes",
    [
        {"poster_url": "javascript:alert(1)"},
        {"duration_minutes": 0},
        {"duration_minutes": None},
        {"genre_ids": []},
        {"title": ""},
        {"description": None},
        {"poster_url": None},
    ],
)
async def test_movie_validation(catalog: Catalog, changes: dict[str, object]) -> None:
    body = movie_body(catalog.genre_id)

    response = await catalog.admin.call("POST", "/movies", json=body | changes)

    assert_error(response, 422, "validation_error")


async def test_movie_update_replaces_only_sent_fields(catalog: Catalog) -> None:
    path = f"/movies/{catalog.movie_id}"

    first = await catalog.admin.data(
        "PATCH", path, json={"year": 2016, "director": "Denis Villeneuve"}
    )
    second = await catalog.admin.data(
        "PATCH", path, json={"year": None, "genre_ids": [catalog.genre_id]}
    )

    assert first["year"] == 2016
    assert second["year"] is None
    assert second["director"] == "Denis Villeneuve"
    assert_error(
        await catalog.admin.call("PATCH", path, json={"genre_ids": [999999]}),
        404,
        "genre_not_found",
    )


async def test_movie_search_and_genre_filter(catalog: Catalog) -> None:
    admin = catalog.admin
    hits = await admin.data("GET", "/movies", params={"search": "rriv"})
    none = await admin.data("GET", "/movies", params={"search": "nothing"})
    genre = await admin.data("GET", "/movies", params={"genre_id": catalog.genre_id})
    other = await admin.data("GET", "/movies", params={"genre_id": 999999})

    assert [movie["id"] for movie in hits["items"]] == [catalog.movie_id]
    assert none["items"] == [] and none["meta"]["total_pages"] == 0
    assert genre["meta"]["total_items"] == 1
    assert other["meta"]["total_items"] == 0


async def test_movie_with_showtimes_is_protected(catalog: Catalog) -> None:
    await catalog.showtime()
    path = f"/movies/{catalog.movie_id}"

    assert_error(await catalog.admin.call("DELETE", path), 409, "movie_in_use")
    assert_error(
        await catalog.admin.call("PATCH", path, json={"duration_minutes": 200}),
        409,
        "movie_duration_locked",
    )
    assert (
        await catalog.admin.call("PATCH", path, json={"duration_minutes": 120})
    ).status_code == 200


async def test_movie_delete(catalog: Catalog) -> None:
    path = f"/movies/{catalog.movie_id}"

    assert (await catalog.admin.call("DELETE", path)).status_code == 204
    for method in ("GET", "DELETE"):
        assert_error(await catalog.admin.call(method, path), 404, "movie_not_found")
    assert_error(
        await catalog.admin.call("PATCH", path, json={"title": "X"}),
        404,
        "movie_not_found",
    )


async def test_auditorium_lifecycle(admin: Client) -> None:
    body = {"name": "Big", "row_count": 26, "seats_per_row": 50}
    room = await admin.data("POST", "/auditoriums", json=body)
    path = f"/auditoriums/{room['id']}"

    assert room["capacity"] == 1300
    assert_error(
        await admin.call("POST", "/auditoriums", json=body), 409, "auditorium_exists"
    )
    renamed = await admin.data("PATCH", path, json={"name": "Huge"})
    assert await admin.data("GET", "/auditoriums") == [renamed]
    assert (await admin.call("DELETE", path)).status_code == 204
    assert_error(await admin.call("DELETE", path), 404, "auditorium_not_found")
    assert_error(
        await admin.call("PATCH", path, json={"name": "X"}),
        404,
        "auditorium_not_found",
    )


async def test_auditorium_in_use_cannot_be_deleted(catalog: Catalog) -> None:
    await catalog.showtime()

    response = await catalog.admin.call(
        "DELETE", f"/auditoriums/{catalog.auditorium_id}"
    )

    assert_error(response, 409, "auditorium_in_use")


async def test_regular_users_only_read_the_catalog(
    user: Client, catalog: Catalog
) -> None:
    starts_at = in_hours(5).isoformat()
    writes = [
        ("POST", "/genres", {"name": "X"}),
        ("PUT", f"/genres/{catalog.genre_id}", {"name": "X"}),
        ("DELETE", f"/genres/{catalog.genre_id}", None),
        (
            "POST",
            "/movies",
            movie_body(catalog.genre_id),
        ),
        ("PATCH", f"/movies/{catalog.movie_id}", {"title": "X"}),
        ("DELETE", f"/movies/{catalog.movie_id}", None),
        ("GET", "/auditoriums", None),
        ("POST", "/auditoriums", {"name": "X", "row_count": 1, "seats_per_row": 1}),
        ("PATCH", f"/auditoriums/{catalog.auditorium_id}", {"name": "X"}),
        ("DELETE", f"/auditoriums/{catalog.auditorium_id}", None),
        (
            "POST",
            "/showtimes",
            {
                "movie_id": catalog.movie_id,
                "auditorium_id": catalog.auditorium_id,
                "starts_at": starts_at,
                "price": "1",
            },
        ),
        ("PATCH", "/showtimes/1", {"price": "1"}),
        ("POST", "/showtimes/1/cancel", None),
        ("DELETE", "/showtimes/1", None),
        ("GET", "/admin/reservations", None),
        ("GET", "/reports/revenue?date_from=2030-01-01&date_to=2030-01-02", None),
        ("GET", "/reports/showtimes?date_from=2030-01-01&date_to=2030-01-02", None),
    ]

    for method, path, body in writes:
        response = await user.call(method, path, json=body)
        assert_error(response, 403, "admin_required")
    assert (await user.call("GET", "/genres")).status_code == 200
    assert (await user.call("GET", f"/movies/{catalog.movie_id}")).status_code == 200
