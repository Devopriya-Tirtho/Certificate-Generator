# Certificate Generator

Bulk-generate course certificates in PDF format from a Canva design.

## What it does

Given:
- course name
- participant name
- date
- instructor name
- signature image

this tool generates one PDF certificate per participant.

## 1) Prepare your Canva design

1. In Canva, export your certificate design as **PNG** (recommended) at high quality.
2. Save it as `assets/certificate-background.png` (or update the config file path).
3. Note canvas size in pixels (for example 1122x794). Use the same values in config `page.width` and `page.height`.

## 2) Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 3) Create template config

Copy and edit the example:

```bash
cp template_config.example.json template_config.json
```

Edit `template_config.json`:
- `background_image`: your exported Canva image
- `fields`: x/y coordinates for each text field
- `signature`: placement for signature image
- `fonts`: optional custom TTF fonts (leave empty if using built-in fonts)

> Coordinate origin is bottom-left of the page.

## 4) Prepare recipients CSV

```csv
course_name,participant_name,date,instructor_name,signature_path
Python for Data Science,Alex Johnson,2026-04-23,Dr. Maria Lee,/absolute/path/signature.png
```

- `signature_path` is optional per row.
- You can also pass one default signature for all rows using `--signature`.

## 5) Generate certificates

```bash
python3 certificate_generator.py \
  --config template_config.json \
  --recipients recipients.csv \
  --signature /absolute/path/signature.png
```

Generated files are written to `output/` by default.

## Notes

- Supports generating as many certificates as rows in your CSV.
- If a name is too long, font size auto-scales down when `max_width` is set for that field.
- Output file names can be customized using `filename_pattern` in config.
