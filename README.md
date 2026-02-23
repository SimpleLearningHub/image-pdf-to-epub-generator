# Image PDF to EPUB Generator

A Python script that uses Google's Gemini AI to read a PDF file consisting of scanned pages (like a textbook) and creates a beautifully formatted EPUB file with the extracted text and cleanly cropped images. This resulting EPUB file is fully reflowable and can be perfectly used as an e-book on tablets, phones, and e-ink readers.

## Features

- **Text Extraction:** Uses Gemini Vision AI to read scanned pages and extract the textual content into structured Markdown.
- **Image Extraction:** Automatically identifies, bounds, and crops significant figures, diagrams, and photos from the PDF pages.
- **EPUB Compilation:** Merges the extracted Markdown text and cropped inner images into a single standard EPUB file.
- **Auto Cleanup:** Automatically cleans up any temporary high-resolution images after generating the final output.

## Prerequisites

- **Python 3.8+**
- **Google Gemini API Key**: You need an API key from Google AI Studio to perform the vision inferences.

## Setup Instructions

1. **Clone the repository** (or download the project folder).
2. **Create a virtual environment** (recommended):
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```
3. **Install the dependencies**:
   ```bash
   pip install pymupdf Pillow google-generativeai EbookLib Markdown
   ```
4. **Configure your API Key and Prompts**:
   - Open `config.ini` in the root directory.
   - Insert your Gemini API Key in the `api_key` field under the `[Gemini]` section.
   - Verify the `model_name` (e.g., `gemini-2.5-flash` or `gemini-1.5-flash` depending on what you have access to).
   - Ensure the prompt files (`text_prompt.txt` and `image_prompt.txt`) exist in the root folder as defined in the config.

## Folder Structure

- `input/`: Place your source PDF files here.
- `output/`: The generated EPUB files will be saved here.
- `config.ini`: Configuration file containing API keys and settings.
- `main.py`: The entry point script that orchestrates the conversion.
- `text_prompt.txt`: Prompt guiding the AI on how to transcribe the text.
- `image_prompt.txt`: Prompt guiding the AI on how to find bounding boxes for images.

*(The `input` and `output` folders will be created automatically when you run the script, if they don't already exist).*

## Usage

1. Place one or more scanned PDF files into the `input` directory.
2. Run the main script:
   ```bash
   python main.py
   ```
3. The script will process each page, extract the text and bounding boxes, crop the images, compile the final EPUB, and save it to the `output` directory.
4. Enjoy your new EPUB on your favorite e-book reader!

## Troubleshooting

- **No Output / Missing API Key:** Make sure `config.ini` has your valid `api_key`.
- **Unexpected API Errors:** The script will automatically retry up to 3 times per page if an API timeout or error occurs. If it continually fails, check your API quota or internet connection.
