import os
import google.generativeai as genai
from pypdf import PdfReader
import json
import time
from dotenv import load_dotenv

# --- Configuration --- #
# Load environment variables from .env file
load_dotenv() 

# It's much safer to get the API key from an environment variable
# Create a file named ".env" in the same directory and add the line:
# GEMINI_API_KEY="your_actual_api_key_here"
API_KEY = os.getenv("GEMINI_API_KEY")

CURRICULUM_DIR = "curriculum_documents"
OUTPUT_DIR = "generated_questions"

# --- V2 Strategy Configuration --- #
# Ask for fewer questions per API call for higher quality
QUESTIONS_PER_CHUNK = 5
# Break down large documents into smaller chunks (approx. character count)
CHUNK_SIZE = 8000
CHUNK_OVERLAP = 400

# Configure Gemini API
if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Please set it in your .env file.")
genai.configure(api_key=API_KEY)
# Add safety settings to reduce refusal to answer
generation_config = {
  "temperature": 0.7,
  "top_p": 1,
  "top_k": 1,
}
safety_settings = [
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
]
model = genai.GenerativeModel('gemini-flash-latest', 
                              generation_config=generation_config,
                              safety_settings=safety_settings)

# --- Helper Functions --- #

def extract_text_from_pdf(pdf_path):
    """Extracts text from a given PDF file."""
    text = ""
    try:
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            text += page.extract_text() or ""
    except Exception as e:
        print(f"Error extracting text from {pdf_path}: {e}")
    return text

def chunk_text(text, chunk_size, chunk_overlap):
    """Splits text into overlapping chunks."""
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - chunk_overlap
    return chunks

def generate_mcq_from_chunk(text_chunk, topic_name, num_questions):
    """Generates a small number of MCQs from a single text chunk using Gemini."""

    # --- START: NEW PROMPT ---
    prompt = f"""You are an expert dental curriculum professor creating a professional exam.
Your task is to generate {num_questions} challenging multiple-choice questions about '{topic_name}' using the source text below as your absolute source of truth.

**Source Text:**
---
{text_chunk}
---

**CRITICAL Instructions:**
1.  **Standalone Questions:** The question must be a self-contained question about the topic. It should be answerable by a student who has studied the material, not someone who is reading the source document.
2.  **No Document References:** The question, options, and explanation **must not** refer to the source document itself. Avoid phrases like "According to the text," "In section 7.0," "As listed on page 45," or "Based on the curriculum outline."
3.  **Source of Truth:** Every part of the question, especially the correct answer, must be directly supported by the provided source text. Do not use outside knowledge.
4.  **Plausible Distractors:** The incorrect options should be plausible and related to the topic but demonstrably wrong according to the source text.
5.  **JSON Format:** Format your entire response as a single, valid JSON object containing a list called "questions". Each item in the list should be an object with these exact keys: "question", "options" (a dictionary), "correct_answer" (the letter key), and "explanation".

**Example of a GOOD question style:** "What is the primary material used in monolithic zirconia crowns?"
**Example of a BAD question style:** "According to Section 2.1 of the text, what is the primary material used in monolithic zirconia crowns?"

**Example JSON format:**
{{
  "questions": [
    {{
      "question": "What is the primary material used in monolithic zirconia crowns?",
      "options": {{
        "A": "Lithium Disilicate",
        "B": "Porcelain",
        "C": "Zirconium Oxide",
        "D": "Gold Alloy"
      }},
      "correct_answer": "C",
      "explanation": "Monolithic zirconia crowns are known for their high strength because they are milled from a solid block of zirconium oxide. The other materials are used for different types of crowns or restorations."
    }}
  ]
}}
"""
    # --- END: NEW PROMPT ---
    try:
        response = model.generate_content(prompt)
        # Clean the response to ensure it's valid JSON
        cleaned_response = response.text.strip().replace("```json", "").replace("```", "")
        return json.loads(cleaned_response)
    except json.JSONDecodeError:
        print("  !! Failed to decode JSON. Model may have returned a poorly formatted response.")
        print(f"  -- Raw Response: {response.text[:200]}...")
        return None
    except Exception as e:
        print(f"  !! An unexpected error occurred during API call: {e}")
        return None

# --- Main Logic --- #
if __name__ == "__main__":
    topic_files = {
        "Dental Technology": [
            "t0cc628fd7b3da864412df3cf2a2b3bb3.pdf",
            "j8e1db42d2e3079184fcc82439baa1106.pdf"
        ],
        "Dental Therapy": [
            "Jc17da1b8d96773f46143848ba7336d24.pdf"
        ],
        "General Dentistry": [
            # The original file
            "Dentistry Students Handbook 24.pdf",
            # --- ADD THE NEW FILES HERE ---
            "College_Prospectus_2020-2022.pdf",
            "copy-of-guideline-on-minimum-standard-red-book.pdf",
            "FAMILYDENTISTRY-RESIDENCYTRAININGCURRICULUMANDHANDBOOK.pdf"
        ]
    }

    for topic, filenames in topic_files.items():
        print(f"\n{'='*20}\nProcessing topic: {topic}\n{'='*20}")
        combined_text = ""
        for filename in filenames:
            pdf_path = os.path.join(CURRICULUM_DIR, filename)
            if os.path.exists(pdf_path):
                print(f"  - Extracting text from: {filename}")
                combined_text += extract_text_from_pdf(pdf_path)
            else:
                print(f"  - Warning: File not found: {pdf_path}")
        
        if not combined_text:
            print(f"No text extracted for {topic}. Skipping.")
            continue

        text_chunks = chunk_text(combined_text, CHUNK_SIZE, CHUNK_OVERLAP)
        print(f"  - Text extracted and split into {len(text_chunks)} chunks.")
        
        all_questions_for_topic = []
        target_question_count = 100 # Total questions you want for this topic

        for i, chunk in enumerate(text_chunks):
            if len(all_questions_for_topic) >= target_question_count:
                print("  - Reached target number of questions. Moving to next topic.")
                break
            
            print(f"  - Processing chunk {i+1}/{len(text_chunks)}...")
            generated_data = generate_mcq_from_chunk(chunk, topic, QUESTIONS_PER_CHUNK)
            
            if generated_data and "questions" in generated_data:
                questions_from_chunk = generated_data["questions"]
                all_questions_for_topic.extend(questions_from_chunk)
                print(f"    -> Generated {len(questions_from_chunk)} questions. Total for topic: {len(all_questions_for_topic)}")
            else:
                print("    -> Failed to generate questions for this chunk.")

            # API Rate Limiting: Be nice to the API to avoid errors
            time.sleep(2) 

        print(f"\n  - Finished processing {topic}. Generated a total of {len(all_questions_for_topic)} questions.")

        if all_questions_for_topic:
            output_filename = os.path.join(OUTPUT_DIR, f"{topic.replace(' ', '_')}_questions.json")
            with open(output_filename, "w", encoding="utf-8") as f:
                json.dump(all_questions_for_topic, f, indent=4)
            print(f"  - Successfully saved questions to {output_filename}")

    print("\n\nQuestion generation process completed.")
