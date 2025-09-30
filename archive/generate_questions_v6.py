import os
import google.generativeai as genai
from google.generativeai.types import generation_types
from pypdf import PdfReader
import json
import time
from dotenv import load_dotenv

# --- Configuration ---
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

# MAKE SURE THESE FOLDER NAMES ARE CORRECT FOR YOUR SETUP
CURRICULUM_DIR = "curriculum_documents"
OUTPUT_DIR = "generated_questions"
QUESTIONS_PER_TOPIC_LEVEL = 100

# --- V6 Robustness Configuration ---
MAX_RETRIES = 5
INITIAL_BACKOFF_DELAY = 2  # seconds

# --- Strategy Configuration ---
QUESTIONS_PER_CHUNK = 4
CHUNK_SIZE = 8000
CHUNK_OVERLAP = 400

# --- Gemini API Configuration ---
if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Please set it in your .env file.")
genai.configure(api_key=API_KEY)
generation_config = {"temperature": 0.7, "top_p": 1, "top_k": 1}
safety_settings = [
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
]
# Using gemini-2.5-flash is a smart choice for speed and cost efficiency
model = genai.GenerativeModel('gemini-flash-latest', generation_config=generation_config, safety_settings=safety_settings)

# --- Helper Functions ---
def extract_text_from_pdf(pdf_path):
    """Extracts text from a given PDF file."""
    text = ""
    try:
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            # Add a space to ensure words from different pages don't merge
            text += (page.extract_text() or "") + " "
    except Exception as e:
        print(f"  !! Error extracting text from {pdf_path}: {e}")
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

# --- V5 Robust API Wrapper ---
def call_gemini_with_retry(prompt, parsing_func):
    """
    Calls the Gemini API, handles errors with retries and exponential backoff,
    and uses a parsing function to validate the response.
    """
    for attempt in range(MAX_RETRIES):
        try:
            response = model.generate_content(prompt)
            return parsing_func(response.text)
        except generation_types.StopCandidateException as e:
            print(f"    !! Attempt {attempt + 1}/{MAX_RETRIES} failed: Content blocked by safety filter. Skipping chunk. {e}")
            return None
        except Exception as e:
            print(f"    !! Attempt {attempt + 1}/{MAX_RETRIES} failed: {type(e).__name__} - {e}")
            if attempt < MAX_RETRIES - 1:
                delay = INITIAL_BACKOFF_DELAY * (2 ** attempt)
                print(f"    -- Waiting for {delay} seconds before retrying...")
                time.sleep(delay)
            else:
                print("    !! Max retries reached. Failing this chunk.")
                return None
    return None

# --- V5 Functions with Retry Logic ---
def is_chunk_relevant(text_chunk, topic_name):
    """Performs the pre-check using the robust wrapper."""
    print("    - Performing relevance pre-check...", end="")
    prompt = f"""
    You are an efficiency expert. Your task is to determine if the following text chunk contains substantive, professionally relevant information for the topic of '{topic_name}' suitable for creating exam questions.

    Do NOT consider: title pages, tables of contents, staff lists, blank pages, publication details, or simple lists of names.
    DO consider: detailed descriptions of procedures, clinical guidelines, anatomical details, material properties, ethical rules, and curriculum objectives.

    Analyze the text below and answer with only a single word: YES or NO.

    --- TEXT CHUNK ---
    {text_chunk[:1500]}
    --- END TEXT CHUNK ---
    """

    def parse_relevance(text):
        decision = text.strip().upper()
        if "YES" in decision: return True
        if "NO" in decision: return False
        raise ValueError("Invalid response for relevance check. Expected YES or NO.")

    result = call_gemini_with_retry(prompt, parse_relevance)
    if result:
        print(" Relevant. Proceeding.")
        return True
    else:
        print(" Irrelevant or failed check. Skipping.")
        return False

def generate_mcq_from_chunk(text_chunk, topic_name, level, num_questions):
    """Generates MCQs with persona-based difficulty using the robust wrapper."""
    persona_instructions = {
        "Level_12-13_Foundational": "Your persona is a professor setting an exam for junior practitioners. Focus on foundational knowledge: definitions, classifications, anatomical structures, and basic procedures (e.g., 'What is...', 'Identify the purpose of...').",
        "Level_14-15_Application": "Your persona is a board examiner for senior practitioners. Focus on clinical application and decision-making. Frame questions as mini-scenarios (e.g., 'A patient presents with...', 'What is the most appropriate next step...').",
        "Level_16-17_Synthesis": "Your persona is a senior consultant creating an exam for specialists. Focus on complex cases, managing complications, and multi-disciplinary considerations (e.g., 'A patient with a complex medical history requires... How would you modify the standard treatment plan?').",
        "Dental Technology": "Your persona is Head of a Dental Technology laboratory. Focus strictly on topics relevant to a Dental Technologist: material fabrication, prosthetics construction, lab equipment, and quality control. Avoid clinical diagnosis.",
        "Dental Therapy": "Your persona is a senior Dental Therapist educator. From the provided general dentistry text, generate questions ONLY on topics within a Dental Therapist's scope of practice: preventive procedures, oral hygiene, scaling, taking impressions, and patient education. IGNORE complex surgery or prosthodontics."
    }
    level_instruction = persona_instructions.get(level, persona_instructions.get(topic_name, "Generate standard professional questions on the topic."))

    prompt = f"""You are an expert creating a professional dental board examination.
**YOUR SPECIFIC PERSONA & INSTRUCTIONS FOR THIS TASK:**
{level_instruction}

**SOURCE TEXT (Absolute Truth):**
---
{text_chunk}
---

**CRITICAL RULES:**
1. Generate exactly {num_questions} multiple-choice questions based ONLY on the source text.
2. The questions must be standalone and professional. Do NOT reference the source document.
3. Format your entire response as a single, valid JSON object containing a list called "questions".
4. Each question object must have these keys: "question", "options" (a dictionary), "correct_answer", and "explanation".
"""
    
    def parse_mcq_json(text):
        cleaned_response = text.strip().replace("```json", "").replace("```", "")
        data = json.loads(cleaned_response)
        if "questions" not in data or not isinstance(data["questions"], list):
            raise ValueError("JSON is valid but missing the 'questions' list.")
        return data

    return call_gemini_with_retry(prompt, parse_mcq_json)

# --- V6: The State Management and Saving Function ---
def save_progress(filepath, task_data, all_questions, current_chunk_index, total_chunks):
    """Saves the current progress to a stateful JSON file."""
    state = {
        "metadata": {
            "topic": task_data["topic"],
            "level": task_data["level"],
            "source_files": task_data["files"],
            "total_chunks": total_chunks,
            "last_processed_chunk_index": current_chunk_index,
            "total_questions_generated": len(all_questions),
            "timestamp": time.time()
        },
        "questions": all_questions
    }
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=4)
    except Exception as e:
        print(f"  !! CRITICAL: Failed to save progress to {filepath}: {e}")

# --- V6 Main Logic ---
if __name__ == "__main__":
    generation_tasks = [
        {"topic": "Dentistry", "level": "Level_12-13_Foundational", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]},
        {"topic": "Dentistry", "level": "Level_14-15_Application", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]},
        {"topic": "Dentistry", "level": "Level_16-17_Synthesis", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]},
        {"topic": "Dental Technology", "level": "Dental Technology", "files": ["Technologist_j8e1db42d2e3079184fcc82439baa1106.pdf", "Technologist_t0cc628fd7b3da864412df3cf2a2b3bb3.pdf"]},
        {"topic": "Dental Therapy", "level": "Dental Therapy", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]}
    ]

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for task in generation_tasks:
        topic, level, filenames = task["topic"], task["level"], task["files"]
        print(f"\n{'='*30}\nStarting Task: {topic} - {level}\n{'='*30}")
        
        output_filename = os.path.join(OUTPUT_DIR, f"{topic.replace(' ', '_')}_{level}_questions.json")

        start_chunk_index = 0
        all_questions_for_task = []
        if os.path.exists(output_filename):
            try:
                with open(output_filename, 'r', encoding='utf-8') as f:
                    existing_data = json.load(f)
                    if 'metadata' in existing_data and 'questions' in existing_data:
                        start_chunk_index = existing_data['metadata'].get('last_processed_chunk_index', -1) + 1
                        all_questions_for_task = existing_data['questions']
                        print(f"  -> Resuming task. Found {len(all_questions_for_task)} questions.")
                        print(f"  -> Starting from chunk {start_chunk_index + 1}.")
            except (json.JSONDecodeError, KeyError):
                print(f"  - WARNING: State file {output_filename} is corrupt. Deleting and starting fresh.")
                os.remove(output_filename)
                start_chunk_index = 0
                all_questions_for_task = []

        combined_text = ""
        for filename in filenames:
            pdf_path = os.path.join(CURRICULUM_DIR, filename)
            if os.path.exists(pdf_path):
                print(f"  - Extracting text from: {filename}")
                combined_text += extract_text_from_pdf(pdf_path)
            else:
                print(f"  - WARNING: File not found: {pdf_path}")
        
        if not combined_text:
            print("  - No text found. Skipping task.")
            continue

        text_chunks = chunk_text(combined_text, CHUNK_SIZE, CHUNK_OVERLAP)
        total_chunks = len(text_chunks)
        print(f"  - Text split into {total_chunks} chunks.")
        
        # Only run loop if we haven't already finished
        if start_chunk_index >= total_chunks:
            print("  - Task already complete. Skipping.")
            continue

        for i in range(start_chunk_index, total_chunks):
            chunk = text_chunks[i]
            if len(all_questions_for_task) >= QUESTIONS_PER_TOPIC_LEVEL:
                print("  - Reached target question count. Task complete.")
                break
            
            print(f"\n  - Processing chunk {i + 1}/{total_chunks}...")
            if not is_chunk_relevant(chunk, topic):
                save_progress(output_filename, task, all_questions_for_task, i, total_chunks)
                time.sleep(1)
                continue
            
            generated_data = generate_mcq_from_chunk(chunk, topic, level, QUESTIONS_PER_CHUNK)
            
            if generated_data and "questions" in generated_data:
                questions = generated_data["questions"]
                all_questions_for_task.extend(questions)
                print(f"    -> Generated {len(questions)} questions. Total for task: {len(all_questions_for_task)}")
            
            save_progress(output_filename, task, all_questions_for_task, i, total_chunks)
            time.sleep(2)

        print(f"\n  - Finished task: {topic} - {level}. Total questions: {len(all_questions_for_task)}.")

    print("\n\nAll generation tasks completed.")