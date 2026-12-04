# Supported Documents & Ingestion

Vashist AI processes local PDFs, PowerPoint decks (`.pptx`), folders, and live web URLs through a multimodal extraction pipeline (`src/document_loader.py`), keeping tables intact, captioning visual figures locally, and tracking source ownership in ChromaDB and `sources.json`.

---

## Ingestion Flow

```mermaid
flowchart LR
    A["/add &lt;path | dir | url&gt;"] --> B["cli_pkg.inputs.resolve_inputs()"]
    B --> C["src.document_loader.Loaders"]
    C --> T["Tables (metadata: type='table')"]
    C --> P["Prose Text (metadata: type='text')"]
    C --> IMG["Images (.temp-images/)"]
    IMG --> SVG["PyMuPDF SVG -> PNG"]
    SVG --> CAP["src.captioner.CaptionGenerator"]
    P --> CHK["src.chunking.chunking() (512 tok / 75 overlap)"]
    T --> SKIP["Kept Atomic (Unsplit)"]
    CHK --> EMB["src.embedding.Embeddings"]
    SKIP --> EMB
    CAP --> EMB
    EMB --> VS["src.vector_storage.VectorStore (ChromaDB)"]
    VS --> TAG["ENGINE.tag_source(source_key)"]
```

---

## Document Formats

### PDF Documents (`.pdf`)

Handled by `Loaders.pdf_loader()` via **PyMuPDF (`pymupdf`)** page by page:

1. **Atomic Table Extraction:** Each page is scanned with `page.find_tables()`. Every detected table is serialized into GitHub-Flavored Markdown (`tab.to_markdown()`) and stored as a standalone `Document` prefixed with `Table <n> (Page <p>):` and `metadata={"source": file_path, "page": page_num, "type": "table"}`.
2. **Non-Duplicated Body Prose:** Text blocks from `page.get_text("blocks")` are checked against table bounding boxes. Any block whose area overlaps a table rectangle by more than `50%` (`> 0.5`) is excluded from prose so tables are never indexed twice.
3. **Embedded Images:** `page.get_images(full=True)` extracts raw image bytes into `.temp-images/pdf_<uuid>.<ext>` with `source` and `page` metadata.

---

### PowerPoint Presentations (`.pptx`)

Handled by `Loaders.ppt_loader()` via **`python-pptx`** slide by slide:

- **Slide Tables:** `shape.has_table` shapes are serialized via `_ppt_table_to_markdown()` into atomic `type="table"` documents labeled `Slide <n> (<title>) - Table <k>:`.
- **Slide Text Frames:** Non-table `shape.has_text_frame` shapes are combined per slide with `page` set to the 0-based slide index.
- **Embedded Slide Media:** Shapes with `shape.image` extract image blobs into `.temp-images/ppt_<uuid>.<ext>`.

---

### Web Pages (`http://` and `https://`)

Handled by `UrlLoader` via **Jina Reader AI** (`https://r.jina.ai/<url>`):

- Sends `X-Retain-Images: all`, `X-With-Shadow-Dom: true`, `X-With-Iframe: true`, and `X-Cache-Tolerance: 3600` (using `JINA_API_KEY` from `.env`).
- **Markdown Table Separation:** `_extract_markdown_tables_from_text()` parses GFM pipe-and-separator tables out of the returned Markdown and prepends the nearest preceding Markdown heading (`Section: <heading>`).
- **Web Images & SVG Conversion:** Markdown image links (`![alt](url)`) are resolved via `urljoin()`, downloaded to `.temp-images/`, and any `.svg` files are rasterized to `.png` via `Loaders.convert_all_svgs_to_png()` (PyMuPDF `page.get_pixmap()`) before captioning.

!!! warning "Jina API Key Requirement"
    Ingesting web URLs requires network access and `JINA_API_KEY` in `.env` (`JINA_API_KEY="..."`). Local `.pdf` and `.pptx` ingestion is 100% offline.

---

## Visual Captioning Workflow

`src/captioner.py::CaptionGenerator` indexes extracted diagrams, charts, and slides cleanly without wasting compute on UI icons or spacer pixels:

1. **Size & Dimension Filter:** Images must be larger than **`5 KB`** and strictly larger than **`500 × 500` pixels**.
2. **Thumbnail Normalization:** Valid images are converted to RGB, downscaled in memory to at most **`1280 × 1280`** (`JPEG`, quality `92`), and written to a temporary `*_resized.jpg` file that is removed in a `finally` block right after inference.
3. **Structured VLM Prompt:** Calls `ollama.chat(model=settings.captioner_model_name, ...)` with `think=False`, `temperature=0.1`, `num_predict=600`, producing:
   - `1. Visual Summary`: Figure/diagram type and concept explained.
   - `2. Extracted Text`: Transcribed labels, headings, equations, and values.
4. **Storage:** Captions are embedded alongside text chunks using `nomic-embed-text` and added to ChromaDB via `VectorStore.add_visuals()` with their local `uris` preserved.

---

## Chunking Strategy & Re-Indexing

- **Tokenizer Calibration:** `src/chunking.py` loads the cached Hugging Face tokenizer from `hugging-face/qwen_tokenizer/` with `local_files_only=True`.
- **Prose vs. Tables:**
  - `type != "table"` documents are split using `RecursiveCharacterTextSplitter.from_huggingface_tokenizer()` with **`chunk_size=512`** tokens, **`chunk_overlap=75`** tokens, and separators `["\n\n", "\n", " ", ""]`.
  - `type == "table"` documents bypass splitting completely (`prose_chunks + table_docs`), preserving Markdown headers and columns together.
- **Metadata & Change Detection:**
  - `cli_pkg/engine.py::Engine.tag_source()` writes `"source_key": source_path` onto every Chroma record ID for that source so `/ask` filters strictly within the active chat's scope.
  - `sources.json` tracks file modification timestamps (`mtime`). Re-running `/add` skips unchanged files (`mtime` match), automatically deletes old Chroma IDs if a file changed on disk, and re-indexes it cleanly.
