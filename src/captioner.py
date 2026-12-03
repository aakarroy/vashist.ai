import os
import tqdm
from PIL import Image
import logging
import ollama
from config import get_settings

settings = get_settings()

logger = logging.getLogger(__name__)

CAPTION_PROMPT = """Analyze this study image for a search index. Output two concise, factual sections without filler:
1. Visual Summary: Describe the diagram, chart, figure, or visual structure and the concept it explains.
2. Extracted Text: Transcribe all visible labels, headings, equations, and table values accurately."""

class CPUOnlyError(RuntimeError):
    """Raised when CaptionGenerator detects CPU-only environment and needs user confirmation."""
    pass

class CaptionGenerator:
    def __init__(self, model_name=f"{settings.captioner_model_name}", allow_cpu=True):
        # print(f"Generating Captions via {model_name}")
        self.model = model_name

    def generate_caption(self,imgs):
        logger.info(f"Generating Captions...")
        min_kb = 5
        valid_images = []
        for img in imgs:
            img_path = img["image_path"]
            if(str(img_path).endswith(".svg")):
                img_path = str(img_path).replace(".svg",".png")
                img["image_path"] = img_path
            file_size_kb = os.path.getsize(img_path) / 1024
            if(file_size_kb>min_kb):
                with Image.open(img_path) as pil_img:
                    width, height = pil_img.size        
                if width > 500 and height > 500:
                    valid_images.append(img)
        captioned_images = []
        logger.info(f"Generating Captions....")
        for img in tqdm.tqdm(valid_images,desc="Captioning Images"):
            img_path = img["image_path"]
            temp_image = f"{img_path}_resized.jpg"
            with Image.open(img_path).convert("RGB") as pil_img:
                pil_img.thumbnail((1280, 1280))
                pil_img.save(temp_image,format="JPEG",quality=92)
            try:
                response = ollama.chat(
                    model=self.model,
                    messages = [{
                        "role" : "user",
                        "content" : CAPTION_PROMPT,
                        "images" : [temp_image]
                    }],
                    think=False,
                    options={"temperature":0.1,"num_predict":600},
                )
                generated_text = response["message"]["content"].strip()
                captioned_images.append({
                        "caption": generated_text,
                        "image_path": img_path,
                        "metadata": img["metadata"]
                })
            finally:
                if(os.path.exists(temp_image)):
                    os.remove(temp_image)

        return captioned_images