import asyncio
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy import update

from src.config.database import get_session_factory
from src.models.user_models import Role, User
from tests.conftest import (
    Client,
    ClientFactory,
    assert_error,
    image,
    stored_photos,
)


async def test_update_profile_returns_the_profile(user: Client) -> None:
    updated = await user.data("PATCH", "/users/me", json={"full_name": " Eva Paz "})

    assert updated["full_name"] == "Eva Paz"
    assert updated["email"] == user.email


@pytest.mark.parametrize("body", [{}, {"full_name": None}, {"email": "x@example.com"}])
async def test_update_profile_rejects_invalid_bodies(
    user: Client, body: dict[str, object]
) -> None:
    assert_error(
        await user.call("PATCH", "/users/me", json=body), 422, "validation_error"
    )


async def test_photo_lifecycle_and_privacy(
    user: Client, admin: Client, new_client: ClientFactory
) -> None:
    stranger = await new_client()
    path = f"/users/{user.user_id}/photo"

    # The declared type is wrong on purpose: only the content counts.
    profile = await user.data(
        "PUT", "/users/me/photo", files={"photo": ("x.html", image(), "text/html")}
    )

    assert profile["photo_url"] == f"/api/v1{path}"
    for viewer in (user, admin):
        response = await viewer.call("GET", path)
        assert response.headers["content-type"] == "image/webp"
        assert response.headers["cache-control"] == "private, no-cache"
        with Image.open(BytesIO(response.content)) as photo:
            assert (photo.format, photo.size) == ("WEBP", (512, 512))
    assert_error(await stranger.call("GET", path), 404, "photo_not_found")

    assert (await user.call("DELETE", "/users/me/photo")).status_code == 204
    assert_error(await user.call("GET", path), 404, "photo_not_found")
    assert (await user.data("GET", "/users/me"))["photo_url"] is None


async def test_parallel_uploads_leave_one_photo(user: Client) -> None:
    before = set(stored_photos())
    photo = {"photo": ("x.png", image(), "image/png")}
    responses = await asyncio.gather(
        *(user.call("PUT", "/users/me/photo", files=photo) for _ in range(5))
    )

    assert {item.status_code for item in responses} == {200}
    assert len(set(stored_photos()) - before) == 1
    await user.call("DELETE", "/users/me/photo")
    assert set(stored_photos()) == before


async def test_a_lost_photo_file_answers_not_found(user: Client) -> None:
    photo = {"photo": ("x.png", image(), "image/png")}
    await user.data("PUT", "/users/me/photo", files=photo)
    async with get_session_factory()() as session:
        await session.execute(update(User).values(photo_filename="lost.webp"))
        await session.commit()

    response = await user.call("GET", f"/users/{user.user_id}/photo")

    assert_error(response, 404, "photo_not_found")


async def test_photo_rejects_other_files_and_large_images(user: Client) -> None:
    fake = {"photo": ("x.png", b"<script></script>", "image/png")}
    large = {"photo": ("x.png", image() + b"0" * 2 * 1024 * 1024, "image/png")}

    assert_error(
        await user.call("PUT", "/users/me/photo", files=fake), 422, "invalid_photo"
    )
    assert_error(
        await user.call("PUT", "/users/me/photo", files=large), 413, "photo_too_large"
    )


async def test_admin_lists_and_filters_users(admin: Client, user: Client) -> None:
    everyone = await admin.data("GET", "/users", params={"page_size": 1})
    admins = await admin.data("GET", "/users", params={"role": "admin"})
    found = await admin.data("GET", "/users", params={"search": user.email})
    by_name = await admin.data("GET", "/users", params={"search": "ana roj"})
    literal = await admin.data("GET", "/users", params={"search": "%"})

    assert everyone["meta"] == {
        "page": 1,
        "page_size": 1,
        "total_items": 2,
        "total_pages": 2,
    }
    assert [item["id"] for item in admins["items"]] == [admin.user_id]
    assert [item["id"] for item in found["items"]] == [user.user_id]
    assert len(by_name["items"]) == 2
    assert literal["items"] == []


async def test_promotion_applies_to_the_open_session(
    admin: Client, user: Client
) -> None:
    assert_error(await user.call("GET", "/users"), 403, "admin_required")

    promoted = await admin.data(
        "PATCH", f"/users/{user.user_id}/role", json={"role": "admin"}
    )

    assert promoted["role"] == "admin"
    assert (await user.call("GET", "/users")).status_code == 200


async def test_users_cannot_promote_anyone(user: Client) -> None:
    response = await user.call(
        "PATCH", f"/users/{user.user_id}/role", json={"role": "admin"}
    )

    assert_error(response, 403, "admin_required")


async def test_role_change_errors(admin: Client) -> None:
    own = await admin.call(
        "PATCH", f"/users/{admin.user_id}/role", json={"role": "user"}
    )
    missing = await admin.call(
        "PATCH", f"/users/{uuid4()}/role", json={"role": "admin"}
    )

    assert_error(own, 409, "own_role_change")
    assert_error(missing, 404, "user_not_found")


async def test_two_admins_cannot_demote_each_other(
    admin: Client, new_client: ClientFactory
) -> None:
    other = await new_client(Role.ADMIN)

    responses = await asyncio.gather(
        admin.call("PATCH", f"/users/{other.user_id}/role", json={"role": "user"}),
        other.call("PATCH", f"/users/{admin.user_id}/role", json={"role": "user"}),
    )

    assert sorted(item.status_code for item in responses) == [200, 403]
