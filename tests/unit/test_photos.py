from io import BytesIO

import pytest
from PIL import Image

from src.utils import photos
from src.utils.errors import InvalidPhotoError
from tests.conftest import image


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "WEBP"])
def test_photos_are_encoded_again_without_metadata(kind: str) -> None:
    exif = Image.Exif()
    exif[0x010E] = "private place"

    path = photos.photo_path(photos.store_photo(image(kind, exif=exif)))

    with Image.open(path) as stored:
        assert (stored.format, stored.size) == ("WEBP", (512, 512))
        assert not stored.getexif()
    assert b"private place" not in path.read_bytes()
    photos.erase_photo(path.name)
    assert not path.exists()


@pytest.mark.parametrize(
    "content",
    [b"", b"<svg></svg>", image("GIF"), image()[:60], image("PNG", (5000, 4000))],
    ids=["empty", "svg", "gif", "cut", "too many pixels"],
)
def test_other_files_are_rejected(content: bytes) -> None:
    with pytest.raises(InvalidPhotoError):
        photos.store_photo(content)


def test_large_photos_of_phones_are_accepted() -> None:
    path = photos.photo_path(photos.store_photo(image("JPEG", (8000, 6000))))

    with Image.open(BytesIO(path.read_bytes())) as stored:
        assert stored.size == (512, 512)
    photos.erase_photo(path.name)


def test_names_cannot_leave_the_folder() -> None:
    assert photos.photo_path("../../.env").parent == photos.photo_path("x").parent
