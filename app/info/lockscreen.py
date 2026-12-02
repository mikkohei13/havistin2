"""Phone lockscreen image.

1080×2340 PNG. A recent photo of a rare Finnish taxon fills the frame.
The scientific name is centered 25% from the bottom, with the Finnish
name above it and the Finland count, municipality, and dataset below.
Petrol blue is used when no observation is available.
"""

import math
import random
import sysconfig
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from helpers import common_helpers

WIDTH = 1080
HEIGHT = 2340

# Petrol blue (#005F6A).
PETROL_BLUE = (0, 95, 106)

NAME_COLOR = (255, 255, 255)

FONT_DIR = (
    Path(sysconfig.get_path("purelib"))
    / "matplotlib"
    / "mpl-data"
    / "fonts"
    / "ttf"
)
FONT_PATH = FONT_DIR / "DejaVuSans.ttf"
CURSIVE_FONT_PATH = FONT_DIR / "DejaVuSans-Oblique.ttf"
BLUR_RADIUS = 60
SHADOW_ALPHA = 140


def fetch_finbif_data():
    """Return the observation drawn on the lockscreen.

    Queries go through helpers.common_helpers.fetch_finbif_api.
    """
    observations = fetch_recent_observations()
    if not observations:
        return {}

    observation = random.choice(observations)
    unit = observation.get("unit") or {}
    taxon = (unit.get("linkings") or {}).get("taxon") or {}
    gathering = observation.get("gathering") or {}
    municipality = (gathering.get("interpretations") or {}).get("municipalityDisplayname")
    dataset = dataset_name(observation.get("document") or {})

    data = {}
    scientific = text_value(taxon.get("scientificName"))
    finnish = finnish_name(taxon)
    if scientific:
        data["scientific_name"] = scientific
    if finnish and finnish != scientific:
        data["finnish_name"] = finnish
    count_line = finland_count_line(taxon.get("occurrenceCountFinland"))
    if count_line:
        data["count_line"] = count_line
    place_line = join_place(municipality, dataset)
    if place_line:
        data["place_line"] = place_line
    url = image_url(unit)
    if url:
        data["image"] = download_image(url)
    return data


def fetch_recent_observations():
    for occurrence_max in (50, 200):
        first = query_observations(page=1, occurrence_max=occurrence_max)
        results = first.get("results") or []
        if not results:
            continue
        last_page = first.get("lastPage") or 1
        if last_page > 1:
            page = random.randint(1, last_page)
            if page != 1:
                results = query_observations(page=page, occurrence_max=occurrence_max).get("results") or results
        return results
    return []


def query_observations(page, occurrence_max):
    params = {
        "countryId": "ML.206",
        "time": "2026-11-30/",
        "hasUnitImages": "true",
        "occurrenceCountFinlandMax": occurrence_max,
        "page": page,
        "pageSize": 100,
        "cache": "true",
        "selected": ",".join([
            "document.collectionId",
            "gathering.interpretations.municipalityDisplayname",
            "unit.unitId",
            "unit.linkings.taxon.scientificName",
            "unit.linkings.taxon.vernacularName",
            "unit.linkings.taxon.nameFinnish",
            "unit.linkings.taxon.occurrenceCountFinland",
            "unit.media.fullURL",
            "unit.media.mediaType",
        ]),
    }
    url = "https://api.laji.fi/warehouse/query/unit/list?" + urlencode(params)
    return common_helpers.fetch_finbif_api(url)


def text_value(value):
    if isinstance(value, str):
        return value.strip()
    return ""


def finnish_name(taxon):
    name = text_value(taxon.get("nameFinnish"))
    if name:
        return name
    vernacular = taxon.get("vernacularName")
    if isinstance(vernacular, dict):
        return text_value(vernacular.get("fi"))
    return text_value(vernacular)


def finland_count_line(count):
    if isinstance(count, bool) or not isinstance(count, int):
        return ""
    word = "havainto" if count == 1 else "havaintoa"
    return f"{count} {word} Suomesta"


def dataset_name(document):
    collection_id = text_value(document.get("collectionId")).replace("http://tun.fi/", "")
    if not collection_id:
        return ""
    collection = common_helpers.fetch_finbif_api(
        f"https://api.laji.fi/collections/{collection_id}?langFallback=true"
    )
    return text_value(collection.get("collectionName")) or text_value(collection.get("longName"))


def join_place(municipality, dataset):
    parts = [text_value(municipality), text_value(dataset)]
    return ", ".join(part for part in parts if part)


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


def fitted_font(text, max_size, path, min_size=28):
    max_width = WIDTH - 96
    size = max_size
    while size > min_size:
        font = ImageFont.truetype(path, size)
        if font.getlength(text) <= max_width:
            return font
        size -= 2
    return ImageFont.truetype(path, min_size)


def line_height(font, text):
    bbox = font.getbbox(text)
    return bbox[3] - bbox[1]


def caption_lines(data):
    """Place the caption so the scientific name stays 25% from the bottom."""
    scientific = data.get("scientific_name") or ""
    finnish = data.get("finnish_name") or ""
    count_line = data.get("count_line") or ""
    place_line = data.get("place_line") or ""
    lines = []
    center_y = HEIGHT * 0.75
    gap = 28
    half = 0
    if scientific:
        scientific_font = CURSIVE_FONT_PATH if " " in scientific else FONT_PATH
        font = fitted_font(scientific, 92, scientific_font, min_size=40)
        half = line_height(font, scientific) / 2
        lines.append((scientific, center_y, font))
    if finnish:
        font = fitted_font(finnish, 68, FONT_PATH, min_size=36)
        height = line_height(font, finnish)
        lines.append((finnish, center_y - half - gap - height / 2, font))
    below = center_y + half
    for text, max_size in ((count_line, 46), (place_line, 40)):
        if not text:
            continue
        font = fitted_font(text, max_size, FONT_PATH)
        height = line_height(font, text)
        y = below + gap + height / 2
        lines.append((text, y, font))
        below = y + height / 2
    return lines


def draw_infographics(image, data):
    """Draw the caption."""
    lines = caption_lines(data)
    if not lines:
        return image

    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    for text, y, font in lines:
        shadow_draw.text((WIDTH / 2, y), text, font=font, fill=(0, 0, 0, 255), anchor="mm")
    alpha = shadow.getchannel("A")
    alpha = alpha.filter(ImageFilter.MaxFilter(21))
    alpha = alpha.filter(ImageFilter.GaussianBlur(BLUR_RADIUS))
    peak = alpha.getextrema()[1] or 1
    alpha = alpha.point(lambda value: min(255, int(value * SHADOW_ALPHA / peak)))
    black = Image.new("L", alpha.size, 0)
    shadow = Image.merge("RGBA", (black, black, black, alpha))

    image = Image.alpha_composite(image.convert("RGBA"), shadow)
    draw = ImageDraw.Draw(image)
    for text, y, font in lines:
        draw.text((WIDTH / 2, y), text, font=font, fill=NAME_COLOR, anchor="mm")
    return image.convert("RGB")


def render(data):
    photo = data.get("image")
    if photo is None:
        image = Image.new("RGB", (WIDTH, HEIGHT), PETROL_BLUE)
    else:
        image = fit_cover(photo, WIDTH, HEIGHT)
    return draw_infographics(image, data)


def png_bytes():
    image = render(fetch_finbif_data())
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
