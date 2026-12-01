"""Phone lockscreen image.

1080×2340 PNG. A recent photo of a rare Finnish taxon fills the frame,
with the taxon name centered 25% from the bottom. Petrol blue is used
when no observation is available.
"""

import math
import random
import sysconfig
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

from helpers import common_helpers

WIDTH = 1080
HEIGHT = 2340

# Petrol blue (#005F6A).
PETROL_BLUE = (0, 95, 106)

NAME_COLOR = (255, 255, 255)
NAME_STROKE = (0, 0, 0)

FONT_PATH = (
    Path(sysconfig.get_path("purelib"))
    / "matplotlib"
    / "mpl-data"
    / "fonts"
    / "ttf"
    / "DejaVuSans-Bold.ttf"
)


def fetch_finbif_data():
    """Return the observation drawn on the lockscreen.

    Queries go through helpers.common_helpers.fetch_finbif_api.
    """
    observations = fetch_recent_observations()
    if not observations:
        return {}

    unit = (random.choice(observations).get("unit") or {})
    data = {}
    name = taxon_name(unit)
    if name:
        data["taxon_name"] = name
    url = image_url(unit)
    if url:
        data["image"] = download_image(url)
    return data


def fetch_recent_observations():
    first = query_observations(page=1)
    results = first.get("results") or []
    last_page = first.get("lastPage") or 1
    if not results:
        return []
    if last_page > 1:
        page = random.randint(1, last_page)
        if page != 1:
            results = query_observations(page=page).get("results") or []
    return results


def query_observations(page):
    params = {
        "countryId": "ML.206",
        "time": "2026-11-30/",
        "hasUnitImages": "true",
        "occurrenceCountFinlandMax": 10,
        "page": page,
        "pageSize": 100,
        "cache": "true",
        "selected": ",".join([
            "unit.unitId",
            "unit.linkings.taxon.scientificName",
            "unit.linkings.taxon.vernacularName",
            "unit.media.fullURL",
            "unit.media.mediaType",
        ]),
    }
    url = "https://api.laji.fi/warehouse/query/unit/list?" + urlencode(params)
    return common_helpers.fetch_finbif_api(url)


def taxon_name(unit):
    taxon = (unit.get("linkings") or {}).get("taxon") or {}
    scientific = taxon.get("scientificName")
    if isinstance(scientific, str) and scientific.strip():
        return scientific.strip()
    vernacular = taxon.get("vernacularName")
    if isinstance(vernacular, str) and vernacular.strip():
        return vernacular.strip()
    if isinstance(vernacular, dict):
        for key in ("fi", "sv", "en"):
            value = vernacular.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def image_url(unit):
    for media in unit.get("media") or []:
        if not isinstance(media, dict):
            continue
        if media.get("mediaType") not in (None, "IMAGE"):
            continue
        url = media.get("fullURL")
        if url:
            return url
    return ""


def download_image(url):
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    image = ImageOps.exif_transpose(Image.open(BytesIO(response.content)))
    return image.convert("RGB")


def fit_cover(image, width, height):
    """Scale and center-crop so the photo fills the lockscreen."""
    src_w, src_h = image.size
    scale = max(width / src_w, height / src_h)
    resized = image.resize(
        (math.ceil(src_w * scale), math.ceil(src_h * scale)),
        Image.Resampling.LANCZOS,
    )
    left = (resized.width - width) // 2
    top = (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def taxon_font(text):
    max_width = WIDTH - 96
    size = 92
    while size > 40:
        font = ImageFont.truetype(FONT_PATH, size)
        if font.getlength(text) <= max_width:
            return font
        size -= 4
    return ImageFont.truetype(FONT_PATH, 40)


def draw_infographics(draw, data):
    """Draw the taxon name, centered and 25% up from the bottom."""
    name = data.get("taxon_name") or ""
    if not name:
        return
    draw.text(
        (WIDTH / 2, HEIGHT * 0.75),
        name,
        fill=NAME_COLOR,
        font=taxon_font(name),
        anchor="mm",
        stroke_width=3,
        stroke_fill=NAME_STROKE,
    )


def render(data):
    photo = data.get("image")
    if photo is None:
        image = Image.new("RGB", (WIDTH, HEIGHT), PETROL_BLUE)
    else:
        image = fit_cover(photo, WIDTH, HEIGHT)
    draw = ImageDraw.Draw(image)
    draw_infographics(draw, data)
    return image


def png_bytes():
    image = render(fetch_finbif_data())
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
