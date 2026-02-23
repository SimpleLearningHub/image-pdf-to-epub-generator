import os
import glob
import time
import json
import uuid
import configparser
import fitz  # PyMuPDF
from PIL import Image
import google.generativeai as genai
from ebooklib import epub

MAX_RETRIES = 3

def load_config():
    """
    Loads configuration settings and prompts from local files.
    
    Returns:
        tuple: (api_key, model_name, text_prompt, image_prompt)
    """
    config = configparser.ConfigParser()
    config.read('config.ini')
    
    cfg = config['Gemini']
    api_key = cfg.get('api_key')
    model_name = cfg.get('model_name')
    
    with open(cfg.get('text_prompt_file'), 'r', encoding='utf-8') as f:
        text_prompt = f.read()
        
    with open(cfg.get('image_prompt_file'), 'r', encoding='utf-8') as f:
        image_prompt = f.read()
        
    return api_key, model_name, text_prompt, image_prompt


def extract_page_image(pdf_path, page_num, temp_dir):
    """
    Saves a specific PDF page as a high-resolution PNG image.
    
    Args:
        pdf_path (str): The file path to the source PDF.
        page_num (int): The zero-based index of the page to extract.
        temp_dir (str): The directory where the extracted image will be saved.
        
    Returns:
        tuple: A tuple containing the saved image path, width, and height.
    """
    doc = fitz.open(pdf_path)
    page = doc.load_page(page_num)
    
    zoom = 2
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat)
    
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    img_path = os.path.join(temp_dir, f"fullpage_{page_num}.png")
    img.save(img_path, format="PNG")
    doc.close()
    
    return img_path, img.width, img.height


def extract_text_with_gemini(model, img, text_prompt):
    """
    Extracts the textual markdown content from a given image using the Gemini API.
    
    Args:
        model (genai.GenerativeModel): The configured Gemini instance.
        img (PIL.Image): The loaded image representing the PDF page.
        text_prompt (str): The instructional prompt for text extraction.
        
    Returns:
        str: The extracted markdown text.
    """
    for attempt in range(MAX_RETRIES):
        try:
            response = model.generate_content([text_prompt, img])
            return response.text.strip()
        except Exception as e:
            print(f"Text Extraction retry {attempt+1}/{MAX_RETRIES} failed: {e}")
            time.sleep(2)
    return ""


def extract_images_with_gemini(model, img, image_prompt):
    """
    Identifies significant diagrams and images on a page and retrieves their bounding boxes.
    
    Args:
        model (genai.GenerativeModel): The configured Gemini instance.
        img (PIL.Image): The loaded image representing the PDF page.
        image_prompt (str): The instructional prompt for identifying images.
        
    Returns:
        list: A list of dictionaries containing bounding box coordinates.
    """
    for attempt in range(MAX_RETRIES):
        try:
            response = model.generate_content([image_prompt, img])
            raw_text = response.text.strip()
            
            if raw_text.startswith("```json"): raw_text = raw_text[7:]
            if raw_text.startswith("```"): raw_text = raw_text[3:]
            if raw_text.endswith("```"): raw_text = raw_text[:-3]
            
            if not raw_text: return []
            
            data = json.loads(raw_text)
            return data
        except Exception as e:
            print(f"Image Bounding Box retry {attempt+1}/{MAX_RETRIES} failed: {e}")
            time.sleep(2)
    return []


def crop_image_bounds(original_img_path, img_width, img_height, box_1000, output_path):
    """
    Crops the original full-page image using the normalized bounding box coordinates.
    Gemini vision coordinates are evaluated on a canonical [0-1000] representation.

    Args:
        original_img_path (str): The path to the source full-page image.
        img_width (int): Original bounding box width.
        img_height (int): Original bounding box height.
        box_1000 (list): Bounding box coordinates formatted as [ymin, xmin, ymax, xmax].
        output_path (str): The path to save the generated cropped image.
        
    Returns:
        bool: True if cropping was successful, False otherwise.
    """
    try:
        ymin, xmin, ymax, xmax = box_1000
    except (ValueError, TypeError):
        print(f"Invalid bounding box returned: {box_1000}")
        return False
        
    px_ymin = int((ymin / 1000.0) * img_height)
    px_xmin = int((xmin / 1000.0) * img_width)
    px_ymax = int((ymax / 1000.0) * img_height)
    px_xmax = int((xmax / 1000.0) * img_width)

    crop_box = (px_xmin, px_ymin, px_xmax, px_ymax)

    with Image.open(original_img_path) as img:
        cropped_img = img.crop(crop_box)
        cropped_img.save(output_path, "PNG")
        
    return True


def compile_epub(pdf_filepath, processed_pages_data, temp_dir):
    """
    Compiles the parsed markdown text and intermediate cropped images into an EPUB file.
    
    Args:
        pdf_filepath (str): The source PDF file path.
        processed_pages_data (list): Text and image metadata evaluated for consecutive pages.
        temp_dir (str): The local directory tracking generated images.
        
    Returns:
        str: Absolute or relative output path representing the generated EPUB format.
    """
    book = epub.EpubBook()
    
    base_name = os.path.basename(pdf_filepath).split('.')[0]
    output_filepath = os.path.join("output", f"{base_name}_output.epub")
    
    book.set_identifier(str(uuid.uuid4()))
    book.set_title(base_name)
    book.set_language('en')
    book.add_author("Gemini PDF Extractor")

    import markdown
    
    full_html_content = ""
    image_items = []
    
    for page_num, data in enumerate(processed_pages_data):
        markdown_text = data['text']
        html_segment = ""
        
        for item in data['images']:
            cropped_path = item.get('cropped_path')
            
            if cropped_path and os.path.exists(cropped_path):
                img_name = os.path.basename(cropped_path)
                with open(cropped_path, 'rb') as f:
                    epub_img = epub.EpubItem(
                        uid=f"img_{img_name}", 
                        file_name=f"images/{img_name}", 
                        media_type="image/png", 
                        content=f.read()
                    )
                    book.add_item(epub_img)
                    image_items.append(epub_img)
                
                html_segment += f"<div class='figure'><img src='images/{img_name}'/></div>"
        
        html_segment += markdown.markdown(markdown_text)
                
        full_html_content += f"<div class='page-break' id='page_{page_num}'></div>\n"
        full_html_content += html_segment + "\n<hr/>\n"

    main_chapter = epub.EpubHtml(title="Main Content", file_name="main.xhtml", lang="en")
    main_chapter.content = f"<html><head></head><body>{full_html_content}</body></html>"
    book.add_item(main_chapter)

    book.toc = (epub.Link('main.xhtml', 'Main Content', 'main'),)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    style = '''
    body { font-family: "Times New Roman", Times, serif; }
    .figure { text-align: center; margin-top: 2em; margin-bottom: 2em; }
    img { max-width: 100%; height: auto; border: 1px solid #ccc; }
    hr { margin-top: 3em; margin-bottom: 3em; border: 0; border-top: 1px solid #eee; }
    '''
    nav_css = epub.EpubItem(uid="style_nav", file_name="style/nav.css", media_type="text/css", content=style)
    book.add_item(nav_css)

    book.spine = ['nav', main_chapter]
    
    epub.write_epub(output_filepath, book, {})
    return output_filepath


def process_pdf(pdf_filepath, model, text_prompt, image_prompt):
    """
    Orchestrates the continuous PDF workflow: extracts bounding coordinates and textual
    interpretations over each page, sequentially processes formatting rules, creates the
    standardized EPUB, and finally wraps up temp files cleanup protocols.
    """
    print(f"\nProcessing: {pdf_filepath}")
    
    temp_dir = "temp_processing"
    os.makedirs(temp_dir, exist_ok=True)
    
    doc = fitz.open(pdf_filepath)
    total_pages = len(doc)
    doc.close()
    print(f"Total Pages detected: {total_pages}")
    
    processed_pages = []
    
    try:
        for p_idx in range(total_pages):
            print(f"--- Processing Page {p_idx+1}/{total_pages} ---")
            
            img_path, i_width, i_height = extract_page_image(pdf_filepath, p_idx, temp_dir)
            
            with Image.open(img_path) as pil_img:
                text_content = extract_text_with_gemini(model, pil_img, text_prompt)
                image_data_list = extract_images_with_gemini(model, pil_img, image_prompt)
            
            for idx, img_data in enumerate(image_data_list):
                box = img_data.get("box_2d")
                if box:
                    crop_out_path = os.path.join(temp_dir, f"crop_page{p_idx}_{idx}.png")
                    success = crop_image_bounds(img_path, i_width, i_height, box, crop_out_path)
                    if success:
                        img_data["cropped_path"] = crop_out_path
                        
            processed_pages.append({
                "page": p_idx,
                "text": text_content,
                "images": image_data_list
            })
            
        print(f"\nCompiling EPUB...")
        out_path = compile_epub(pdf_filepath, processed_pages, temp_dir)
        print(f"Successfully generated: {out_path}")
        
    finally:
        print(f"Cleaning up temporary image files...")
        for temp_file in os.listdir(temp_dir):
            file_path = os.path.join(temp_dir, temp_file)
            try:
                if os.path.isfile(file_path):
                    os.unlink(file_path)
            except Exception as e:
                print(f"Failed to delete {file_path}: {e}")
        try:
            os.rmdir(temp_dir)
        except Exception:
            pass


def main():
    api_key, model_name, text_prompt, image_prompt = load_config()

    os.makedirs("input", exist_ok=True)
    os.makedirs("output", exist_ok=True)

    if api_key == "YOUR_GEMINI_API_KEY_HERE":
        print("ERROR: Please update config.ini with your actual Gemini API Key.")
        return
        
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name)
    
    pdf_files = glob.glob(os.path.join("input", "*.pdf"))
    if not pdf_files:
        print("No PDF files found in the 'input' folder.")
        return
        
    for pdf_file in pdf_files:
        process_pdf(pdf_file, model, text_prompt, image_prompt)

if __name__ == "__main__":
    main()
