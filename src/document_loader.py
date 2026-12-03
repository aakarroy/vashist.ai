import os
os.environ["UNSTRUCTURED_DISABLE_NOTICE"] = "1"

import logging
import mimetypes
import re
import time
import uuid
from pathlib import Path
from typing import List
from urllib.parse import urljoin

import pymupdf
import requests
from dotenv import load_dotenv
from langchain_core.document_loaders import BaseLoader
from langchain_core.documents import Document
from pptx import Presentation

from config import get_settings

TEMP_DIR = r".temp-images"

settings = get_settings()
logger = logging.getLogger(__name__)

_MD_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?$")


def _extract_markdown_tables_from_text(
    markdown_text: str, base_metadata: dict
) -> tuple[str, List[Document]]:
    """
    Separates GitHub-Flavored Markdown tables from prose so tables stay atomic
    and aren't duplicated in prose chunks.
    """
    lines = markdown_text.splitlines()
    prose_lines: List[str] = []
    table_docs: List[Document] = []
    last_heading = ""

    i = 0
    n = len(lines)
    while i < n:
        stripped = lines[i].strip()

        if stripped.startswith("#"):
            last_heading = stripped.lstrip("#").strip()

        # Detect start of a Markdown table: pipe row followed by | --- | separator
        if (
            "|" in stripped
            and i + 1 < n
            and _MD_TABLE_SEP_RE.match(lines[i + 1].strip())
        ):
            table_lines = []
            while i < n and "|" in lines[i].strip() and lines[i].strip() != "":
                table_lines.append(lines[i].strip())
                i += 1

            table_md = "\n".join(table_lines)
            prefix = f"Section: {last_heading}\n" if last_heading else ""
            meta = {**base_metadata, "type": "table"}
            table_docs.append(
                Document(page_content=f"{prefix}{table_md}", metadata=meta)
            )
            continue

        prose_lines.append(lines[i])
        i += 1

    cleaned_prose = "\n".join(prose_lines).strip()
    return cleaned_prose, table_docs


class UrlLoader(BaseLoader):
    """Custom URL loader using Jina Reader AI."""

    def __init__(self, url: str):
        self.api_key = settings.jina_api_key
        self.url = url
        self.jina_url = f"https://r.jina.ai/{url}"

    def lazy_load(self):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "X-Retain-Images": "all",
            "X-With-Shadow-Dom": "true",
            "X-With-Iframe": "true",
            "X-Cache-Tolerance": "3600",
        }
        try:
            response = requests.get(url=self.jina_url, headers=headers, timeout=15)
            response.raise_for_status()

            markdown_content = response.text
            base_meta = {"source": self.url}

            # 1. Yield prose Document (tables stripped out)
            cleaned_prose, table_docs = _extract_markdown_tables_from_text(
                markdown_content, base_meta
            )
            if cleaned_prose:
                yield Document(
                    page_content=cleaned_prose,
                    metadata={**base_meta, "type": "text"},
                )

            # 2. Yield each Markdown table as an atomic Document
            for t_doc in table_docs:
                yield t_doc

        except requests.exceptions.RequestException:
            logger.error(f"Error in fetching url: {self.url}")

    def get_images(self, markdown_content: str, save_dir: str = TEMP_DIR) -> List[dict]:
        os.makedirs(save_dir, exist_ok=True)
        raw_matches = re.findall(r"!\[.*?\]\((.*?)\)", markdown_content)

        local_img_paths = []
        for match in raw_matches:
            # Strip optional markdown title attribute: ![alt](url "title")
            clean_target = match.strip().split()[0] if match.strip() else ""
            if not clean_target:
                continue
            abs_url = urljoin(self.url, clean_target)

            try:
                img_response = requests.get(url=abs_url, stream=True, timeout=15)
                img_response.raise_for_status()

                content_type = (img_response.headers.get("content-type") or "").split(";")[0]
                ext = mimetypes.guess_extension(content_type) or ".jpg"

                filename = f"{uuid.uuid4()}{ext}"
                local_path = os.path.join(save_dir, filename)

                with open(local_path, "wb") as img_file:
                    for chunk in img_response.iter_content(8192):
                        img_file.write(chunk)

                local_img_paths.append(
                    {
                        "image_path": local_path,
                        "metadata": {
                            "source": self.url,
                            "type": "image",
                            "image_url": abs_url,
                        },
                    }
                )
            except requests.exceptions.RequestException:
                logger.warning(f"File download unsuccessful: {abs_url}")

        return local_img_paths


class Loaders:
    def __init__(self, sources: List[str], save_dir: str = TEMP_DIR):
        self.sources = sources
        self.save_dir = save_dir
        logger.info("Reading sources and separating them....")
        time.sleep(1)

        self.pdfs: List[str] = []
        self.ppts: List[str] = []
        self.urls: List[str] = []
        self.image_uploads: List[str] = []

        for src in sources:
            lower_src = src.lower()
            if lower_src.startswith(("https://", "http://")):
                # Keep original URL casing so case-sensitive paths don't 404
                self.urls.append(src)
            elif lower_src.endswith(".pdf"):
                self.pdfs.append(src)
            elif lower_src.endswith(".pptx"):
                self.ppts.append(src)

        self.all_doc: List[Document] = []
        self.imgs: List[dict] = []

        if self.pdfs:
            logger.info("Gathering PDFs..")
            time.sleep(1)
            self.pdf_loader()
        if self.ppts:
            logger.info("Gathering PPTs..")
            time.sleep(1)
            self.ppt_loader()
        if self.urls:
            logger.info("Gathering URLs..")
            time.sleep(1)
            self.url_loader()

        self.convert_all_svgs_to_png(self.save_dir)

    def convert_all_svgs_to_png(self, image_dir: str = TEMP_DIR):
        """Converting SVGs to PNGs."""
        image_dir_path = Path(image_dir)
        if not image_dir_path.exists():
            return
        svg_files = list(image_dir_path.glob("**/*.svg"))

        logger.warning(f"Found {len(svg_files)} SVG files to convert...")

        for svg_path in svg_files:
            png_path = svg_path.with_suffix(".png")
            doc = pymupdf.open(svg_path)
            page = doc[0]
            pix = page.get_pixmap()
            pix.save(str(png_path))
            doc.close()
            logger.info(f"Converted: {svg_path.name} -> {png_path.name}")
            svg_path.unlink()

    def pdf_loader(self):
        """Loads .pdf files: extracts Markdown tables, non-table body text, and images."""
        logger.info("Loading PDFs....")
        os.makedirs(self.save_dir, exist_ok=True)

        for file_path in self.pdfs:
            try:
                source_doc = pymupdf.open(file_path)
                for page_num in range(len(source_doc)):
                    page = source_doc[page_num]

                    # 1. Detect and extract structured Markdown tables
                    found_tables = page.find_tables().tables
                    table_rects: List[pymupdf.Rect] = []

                    for t_idx, tab in enumerate(found_tables):
                        table_rects.append(pymupdf.Rect(tab.bbox))
                        md_table = tab.to_markdown().strip()
                        if md_table:
                            self.all_doc.append(
                                Document(
                                    page_content=f"Table {t_idx + 1} (Page {page_num + 1}):\n{md_table}",
                                    metadata={
                                        "source": file_path,
                                        "page": page_num,
                                        "type": "table",
                                    },
                                )
                            )

                    # 2. Extract body text blocks outside table bounding boxes
                    body_blocks: List[str] = []
                    for block in page.get_text("blocks"):
                        # block tuple: (x0, y0, x1, y1, text, block_no, block_type)
                        if block[6] != 0:  # skip non-text blocks
                            continue
                        b_rect = pymupdf.Rect(block[:4])
                        b_area = b_rect.get_area()
                        in_table = (
                            b_area > 0
                            and any(
                                ((b_rect & t_rect).get_area() / b_area) > 0.5
                                for t_rect in table_rects
                            )
                        )
                        if not in_table:
                            cleaned_block = block[4].strip()
                            if cleaned_block:
                                body_blocks.append(cleaned_block)

                    page_prose = "\n\n".join(body_blocks)
                    if page_prose:
                        self.all_doc.append(
                            Document(
                                page_content=page_prose,
                                metadata={
                                    "source": file_path,
                                    "page": page_num,
                                    "type": "text",
                                },
                            )
                        )

                    # 3. Extract embedded images on this page
                    for img in page.get_images(full=True):
                        xref = img[0]
                        base_image = source_doc.extract_image(xref)
                        image_bytes = base_image["image"]
                        image_ext = base_image["ext"]
                        filename = f"pdf_{uuid.uuid4()}.{image_ext}"
                        filepath = os.path.join(self.save_dir, filename)
                        with open(filepath, "wb") as f:
                            f.write(image_bytes)
                        self.imgs.append(
                            {
                                "image_path": filepath,
                                "metadata": {
                                    "source": file_path, 
                                    "page": page_num,
                                    "type": "image",
                                },
                            }
                        )

                source_doc.close()
            except Exception as e:
                logger.critical(f"Loading PDF Failed ({file_path}): {e}")

    @staticmethod
    def _ppt_table_to_markdown(table) -> str:
        """Serializes a python-pptx Table object into GitHub-Flavored Markdown."""
        rows_md: List[str] = []
        for row in table.rows:
            cells = [
                cell.text.strip().replace("\n", " ").replace("|", r"\|")
                for cell in row.cells
            ]
            rows_md.append("| " + " | ".join(cells) + " |")

        if not rows_md:
            return ""

        num_cols = len(table.rows[0].cells)
        separator = "| " + " | ".join(["---"] * num_cols) + " |"
        return "\n".join([rows_md[0], separator] + rows_md[1:])

    def ppt_loader(self):
        """Loads .pptx files: extracts Markdown tables, slide prose, and images."""
        logger.info("Loading PPTs....")
        os.makedirs(self.save_dir, exist_ok=True)

        for file_path in self.ppts:
            try:
                prs = Presentation(file_path)
                for slide_num, slide in enumerate(prs.slides):
                    slide_title = ""
                    if slide.shapes.title and slide.shapes.title.text:
                        slide_title = slide.shapes.title.text.strip()

                    slide_text_parts: List[str] = []
                    table_counter = 0

                    for shape in slide.shapes:
                        # 1. Serialize tables into atomic Markdown Documents
                        if shape.has_table:
                            table_counter += 1
                            md_table = self._ppt_table_to_markdown(shape.table)
                            if md_table:
                                header = (
                                    f"Slide {slide_num + 1} ({slide_title}) - Table {table_counter}:"
                                    if slide_title
                                    else f"Slide {slide_num + 1} - Table {table_counter}:"
                                )
                                self.all_doc.append(
                                    Document(
                                        page_content=f"{header}\n{md_table}",
                                        metadata={
                                            "source": file_path,
                                            "page": slide_num,
                                            "type": "table",
                                        },
                                    )
                                )

                        # 2. Collect non-table text frames
                        elif shape.has_text_frame:
                            text = shape.text_frame.text.strip()
                            if text:
                                slide_text_parts.append(text)

                        # 3. Extract embedded images
                        if hasattr(shape, "image"):
                            image = shape.image
                            filename = f"ppt_{uuid.uuid4()}.{image.ext}"
                            filepath = os.path.join(self.save_dir, filename)
                            with open(filepath, "wb") as f:
                                f.write(image.blob)
                            self.imgs.append(
                                {
                                    "image_path": filepath,
                                    "metadata": {
                                        "source": file_path,
                                        "page": slide_num,
                                        "type": "image",
                                    },
                                }
                            )

                    if slide_text_parts:
                        self.all_doc.append(
                            Document(
                                page_content="\n\n".join(slide_text_parts),
                                metadata={
                                    "source": file_path,
                                    "page": slide_num,
                                    "type": "text",
                                },
                            )
                        )
            except Exception as e:
                logger.critical(f"Error processing PPT {file_path}: {e}")

    def url_loader(self):
        """Loads URLs, separating prose, Markdown tables, and images."""
        logger.info("Loading URLs....")
        try:
            for url in self.urls:
                loader = UrlLoader(url)
                docs = list(loader.lazy_load())
                for doc in docs:
                    if doc.metadata.get("type") != "table":
                        logger.info("Gathering images in URLs..")
                        self.imgs.extend(
                            loader.get_images(markdown_content=doc.page_content)
                        )
                self.all_doc.extend(docs)
        except Exception as e:
            logger.critical(f"Loading URLs Failed: {e}")