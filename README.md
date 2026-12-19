# AI Dress Studio

Streamlit app that lets shoppers preview an **unstitched** fabric as a **stitched** outfit in five designs
before buying (implements the PRD: catalogue, AI visualization, cart/checkout, admin dashboard).

## How the AI part works (read this first)

Groq hosts language/vision models only; it has **no image-generation model**. So the pipeline is:

| Step | Tool | Cost |
|------|------|------|
| Understand the fabric (colours, print, embroidery, styling tips per design) | **Groq vision model** | free tier |
| Show the fabric stitched in 5 designs | **Built-in fabric renderer** (Pillow): your real fabric photo is tiled into garment silhouettes | free, offline, instant |
| Optional "photo-style" render of the chosen design | **Hugging Face FLUX.1-schnell** or **Pollinations** | free tiers |

**Fabric identity is preserved by construction** in the exact-fabric preview because its pixels come from the product photo.
The optional AI photo render *imagines* the print from Groq's description, so it is labelled experimental
and always shown next to the exact preview. The garments are stylised illustrations, not photorealistic
(the PRD's own advice is to validate fabric transfer first - this does that).
If Groq is missing or fails, the app falls back to offline colour analysis; nothing breaks.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # add your GROQ_API_KEY (optional)
streamlit run app.py
```

On first start the app creates `data/` (SQLite DB + images), 4 sample fabrics, the 5 design templates and an admin
account (`ADMIN_EMAIL` / `ADMIN_PASSWORD` from `.env`, default `admin@example.com` / `admin123` - **change it**).

## Deploy on Streamlit Community Cloud

1. Push this folder to a GitHub repo (`.env` and `data/` are git-ignored).
2. On share.streamlit.io choose the repo, main file `app.py`.
3. App settings -> **Secrets**: paste the values from `.streamlit/secrets.toml.example`.
4. **Important:** Community Cloud's disk is ephemeral. Products, users and orders reset when the app restarts.
   For production, move `core/database.py` to a hosted database (Postgres/Supabase) and `core/storage.py` to
   object storage (S3/Cloudinary). Those two files are the only persistence layer.

## Optional AI photo renders

* Hugging Face: create a token with *Inference Providers* permission, set `IMAGE_PROVIDER=huggingface`, `HF_TOKEN=...`.
* Pollinations: set `IMAGE_PROVIDER=pollinations` (add `POLLINATIONS_API_KEY` if their API asks for one).

Free tiers are rate-limited and providers change terms; failures are shown as warnings and never block the exact preview.

## Project layout

```
app.py                  entry point, sidebar navigation
config.py               settings (.env / Streamlit secrets)
core/                   database, auth, catalog, cart+orders, storage, seed data
  database.py  auth.py  catalog.py  orders.py  visualizations.py  storage.py  seed.py  sample_data.py
ai/
  groq_client.py        Groq vision calls (model fallback list, JSON parsing)
  fabric.py             fabric analysis model + offline analyser
  silhouette.py         fabric-exact garment renderer + colour-match score
  generators.py         optional Hugging Face / Pollinations providers
  pipeline.py           stage 1 (5 previews) and stage 2 (final) orchestration
  templates.py          default 5 design templates
ui/                     Streamlit pages: shop, studio, cart, account, admin, auth_page
tests/                  unit tests + UI smoke tests (fake Streamlit)
```

## Customer flow
Browse -> product -> **Visualize with AI** -> Generate 5 designs -> pick one -> exact preview (+ optional AI render)
-> add the *unstitched* fabric to cart (the design is stored only as a reference) -> checkout.
Payment methods are placeholders (COD / manual transfer / demo card): no payment gateway is integrated.

## Admin
Log in as admin -> **Admin**: product CRUD with image upload (add a flat fabric close-up for best AI results),
enable/rename/reorder/add design templates, view AI requests, orders (update status), customers, analytics.

## Tips for good results
* Use a **flat, front-facing fabric close-up** as the fabric image (no model, no folds, little background).
* Use the *Print size* slider to scale large or small prints.
* Change models: set `GROQ_VISION_MODEL` (Groq retires models often; see https://console.groq.com/docs/models).

## Tests
```bash
python -m unittest discover -s tests -t . -v
```
The UI tests use a stand-in for Streamlit so they run anywhere; do a quick manual click-through after installing
Streamlit for the real thing.

## Known limitations
* Garments are stylised silhouettes on a simple mannequin; not photographic try-on (a PRD "future enhancement").
* Printed daily limits (`MAX_REQUESTS_PER_DAY`, `MAX_AI_RENDERS_PER_DAY`) are per user, counted in UTC.
* Single-process SQLite is fine for a demo / small store, not for heavy traffic.
