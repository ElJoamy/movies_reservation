"""Private profile photos. Uploads are encoded again, never stored as received."""

import io
import warnings
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from src.config.settings import get_app_settings, get_log_settings
from src.utils.errors import InvalidPhotoError
from src.utils.executors import PHOTO_EXECUTOR, run_in
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())

PHOTO_MEDIA_TYPE = "image/webp"
_FORMATS = ("JPEG", "PNG", "WEBP")
# Phones produce JPEGs up to 50 MP, but those are decoded at a reduced scale.
_MAX_JPEG_PIXELS = 50_000_000
_MAX_DECODED_PIXELS = 16_000_000
_SIZE = (512, 512)


def photo_path(filename: str) -> Path:
    # Without folders, not even a row changed by hand can reach another file.
    return get_app_settings().photo_directory / Path(filename).name


def _encode(content: bytes) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content), formats=_FORMATS) as image:
                # Known from the header, before decoding any pixel.
                if image.width * image.height > _MAX_JPEG_PIXELS:
                    raise InvalidPhotoError
                # Only changes JPEG: decodes close to the size that is needed.
                image.draft("RGB", (1024, 1024))
                if image.width * image.height > _MAX_DECODED_PIXELS:
                    raise InvalidPhotoError
                upright = ImageOps.exif_transpose(image).convert("RGB")
    except InvalidPhotoError:
        raise
    except Exception as error:  # Pillow raises many types on malformed files
        raise InvalidPhotoError from error
    output = io.BytesIO()
    # A new image has no EXIF, which can include GPS coordinates.
    ImageOps.fit(upright, _SIZE).save(output, format="WEBP", quality=85, exif=b"")
    return output.getvalue()


def store_photo(content: bytes) -> str:
    """Return the name of the new file."""
    encoded = _encode(content)
    path = photo_path(f"{uuid4().hex}.webp")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded)
    return path.name


def erase_photo(filename: str) -> None:
    try:
        photo_path(filename).unlink(missing_ok=True)
    except OSError as error:
        # The account was already updated: only an orphan file remains.
        logger.error("Photo not deleted: type=%s", type(error).__name__)


async def save_photo(content: bytes) -> str:
    return await run_in(PHOTO_EXECUTOR, store_photo, content)


async def delete_photo(filename: str | None) -> None:
    if filename:
        await run_in(PHOTO_EXECUTOR, erase_photo, filename)
