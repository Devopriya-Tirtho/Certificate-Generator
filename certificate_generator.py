#!/usr/bin/env python3
"""Generate course certificates in bulk as PDF files from a Canva-exported design image."""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


@dataclass
class TextStyle:
    x: float
    y: float
    font_name: str
    font_size: int
    color: str = "#000000"
    align: str = "center"
    max_width: Optional[float] = None


@dataclass
class SignatureStyle:
    x: float
    y: float
    width: float
    height: float


@dataclass
class TemplateConfig:
    page_width: float
    page_height: float
    background_image: Path
    output_dir: Path
    fields: Dict[str, TextStyle]
    signature: Optional[SignatureStyle]
    fonts: Dict[str, Path]
    filename_pattern: str


def load_config(config_path: Path) -> TemplateConfig:
    data = json.loads(config_path.read_text(encoding="utf-8"))

    fonts: Dict[str, Path] = {}
    for font_name, font_path in data.get("fonts", {}).items():
        if not font_path:
            continue
        resolved = (config_path.parent / font_path).resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"Font file not found for '{font_name}': {resolved}")
        pdfmetrics.registerFont(TTFont(font_name, str(resolved)))
        fonts[font_name] = resolved

    fields: Dict[str, TextStyle] = {}
    for key, raw in data["fields"].items():
        fields[key] = TextStyle(
            x=raw["x"],
            y=raw["y"],
            font_name=raw["font_name"],
            font_size=raw["font_size"],
            color=raw.get("color", "#000000"),
            align=raw.get("align", "center"),
            max_width=raw.get("max_width"),
        )

    signature = None
    if "signature" in data and data["signature"]:
        raw_sig = data["signature"]
        signature = SignatureStyle(
            x=raw_sig["x"],
            y=raw_sig["y"],
            width=raw_sig["width"],
            height=raw_sig["height"],
        )

    background = (config_path.parent / data["background_image"]).resolve()
    if not background.exists():
        raise FileNotFoundError(f"Background image file not found: {background}")

    output_dir = (config_path.parent / data.get("output_dir", "output")).resolve()

    return TemplateConfig(
        page_width=data["page"]["width"],
        page_height=data["page"]["height"],
        background_image=background,
        output_dir=output_dir,
        fields=fields,
        signature=signature,
        fonts=fonts,
        filename_pattern=data.get("filename_pattern", "{participant_name}_{course_name}.pdf"),
    )


def hex_to_rgb(color_hex: str):
    color_hex = color_hex.strip().lstrip("#")
    if len(color_hex) != 6:
        raise ValueError(f"Invalid color format: {color_hex}. Use #RRGGBB.")
    return tuple(int(color_hex[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def sanitize_filename(text: str) -> str:
    value = re.sub(r"[^\w\-. ]+", "", text).strip().replace(" ", "_")
    return value or "certificate"


def read_recipients(csv_path: Path) -> List[dict]:
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    required = {"course_name", "participant_name", "date", "instructor_name"}
    missing_columns = required - set(rows[0].keys()) if rows else required
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"CSV is missing required columns: {missing}")

    return rows


def fit_text(text: str, style: TextStyle) -> int:
    if not style.max_width:
        return style.font_size

    current_size = style.font_size
    while current_size > 8:
        width = pdfmetrics.stringWidth(text, style.font_name, current_size)
        if width <= style.max_width:
            return current_size
        current_size -= 1
    return current_size


def draw_text(c: canvas.Canvas, text: str, style: TextStyle):
    font_size = fit_text(text, style)
    c.setFont(style.font_name, font_size)
    r, g, b = hex_to_rgb(style.color)
    c.setFillColorRGB(r, g, b)

    if style.align == "left":
        c.drawString(style.x, style.y, text)
    elif style.align == "right":
        c.drawRightString(style.x, style.y, text)
    else:
        c.drawCentredString(style.x, style.y, text)


def render_certificate(
    config: TemplateConfig,
    recipient: dict,
    default_signature: Optional[Path],
) -> Path:
    output_name = config.filename_pattern.format(**{k: sanitize_filename(v) for k, v in recipient.items()})
    output_path = config.output_dir / output_name

    c = canvas.Canvas(str(output_path), pagesize=(config.page_width, config.page_height))
    background = ImageReader(str(config.background_image))
    c.drawImage(background, 0, 0, width=config.page_width, height=config.page_height)

    for field_name, style in config.fields.items():
        if field_name not in recipient:
            raise ValueError(f"Recipient row missing value for field '{field_name}'")
        draw_text(c, str(recipient[field_name]), style)

    signature_path = Path(recipient.get("signature_path", "")).expanduser() if recipient.get("signature_path") else None
    if signature_path and not signature_path.is_absolute():
        signature_path = signature_path.resolve()

    effective_signature = signature_path if signature_path and signature_path.exists() else default_signature
    if effective_signature and config.signature:
        signature_image = ImageReader(str(effective_signature))
        c.drawImage(
            signature_image,
            config.signature.x,
            config.signature.y,
            width=config.signature.width,
            height=config.signature.height,
            preserveAspectRatio=True,
            mask="auto",
        )

    c.showPage()
    c.save()
    return output_path


def generate_certificates(config_path: Path, recipients_path: Path, signature: Optional[Path]):
    config = load_config(config_path)
    recipients = read_recipients(recipients_path)

    config.output_dir.mkdir(parents=True, exist_ok=True)

    created_files: List[Path] = []
    for recipient in recipients:
        created_files.append(render_certificate(config, recipient, signature))

    return created_files


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate one PDF certificate per recipient using a Canva-exported design image."
    )
    parser.add_argument("--config", required=True, type=Path, help="Path to template config JSON file")
    parser.add_argument("--recipients", required=True, type=Path, help="Path to recipients CSV file")
    parser.add_argument(
        "--signature",
        type=Path,
        default=None,
        help="Optional default signature image path used when CSV does not include signature_path",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    created = generate_certificates(args.config.resolve(), args.recipients.resolve(), args.signature)
    print(f"Generated {len(created)} certificate(s):")
    for file in created:
        print(f" - {file}")


if __name__ == "__main__":
    main()
