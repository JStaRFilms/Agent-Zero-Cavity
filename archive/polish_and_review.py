import os
import google.generativeai as genai
from google.generativeai.types import generation_types
import json
import time
from dotenv import load_dotenv

# --- Configuration ---
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

# IMPORTANT: These directories must match your project structure
INPUT_DIR = "generated_questions"  # Reads from here
OUTPUT_DIR_CLEAN = "generated_questions_clean" # Writes clean files here

MAX_RETRIES = 5
INITIAL_BACKOFF_DELAY = 2

# --- Gemini API Configuration ---
if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Please set it in your .env file.")
genai.configure(api_key=API_KEY)
# Set temperature to 0.0 for deterministic classification in the validation step
# and a slightly higher (0.2) for the polishing step to allow for subtle rewrites.
# Since one model instance is used, we'll pick a balance. 0.2 is reasonable.
generation_config = {"temperature": 0.2, "top_p": 1, "top_k": 1} 
safety_settings = [
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
]
model = genai.GenerativeModel('gemini-flash-lite-latest', generation_config=generation_config, safety_settings=safety_settings)

# --- PROMPT TEMPLATES ---

VALIDATION_PROMPT_TEMPLATE = """
You are the Chief Examiner for a national professional dental board. Your task is to perform a quality check on a single question. Is it a VALID question for practicing dentists, or an INVALID question about the curriculum?

A question is INVALID if it tests knowledge ABOUT the educational system, curriculum, or university administration. This includes questions about:
- Course codes, course objectives, or curriculum structure (e.g., "Which objective is from DTE 111?").
- Grading systems, CGPA, or assessment percentages (e.g., "What CGPA is needed for a distinction?").
- Specific details of a student handbook or prospectus.
- The history or administrative structure of a specific university.
- Anything a practicing dentist would not need to know to treat patients and practice professionally.

A question is VALID if it tests professional knowledge relevant to a PRACTICING DENTIST. This includes:
- Clinical procedures, diagnosis, and treatment planning.
- Anatomy, pathology, and materials science.
- Patient management, and professional ethics.
- The question is a standalone test of professional knowledge.

Review the question below and respond with a single word: VALID or INVALID.

--- QUESTION ---
{question_json}
"""

POLISH_PROMPT_TEMPLATE = """
You are a meticulous exam editor. Your task is to polish a single, validated multiple-choice question JSON object.

You have three jobs:

1.  **Correct the `correct_answer` Field:** Ensure it contains ONLY the letter key (e.g., "A", "B", "C", "D"). If it currently contains the full text of an answer, find the matching option and replace the field with its letter key. IMPORTANT: If the original `correct_answer` text does NOT perfectly match any option's value, or if the `options` dictionary is malformed, just return the original `correct_answer` as is.

2.  **Refine Distractors for Clarity:** Analyze the options. If the incorrect options (distractors) are clear and distinct, DO NOT CHANGE THEM. If a distractor is too similar to the correct answer or another distractor, or if it's confusingly phrased, subtly rewrite it to make it more clearly incorrect, while still being plausible. DO NOT change the correct answer itself.

3.  **Remove Curriculum References from Explanation:** The explanation should justify the correct answer based on professional knowledge, not by referencing curriculum sections, page numbers, or course names from the source document. Rewrite the explanation to be self-contained and professionally focused.

Return the entire, polished JSON object. Your response MUST be ONLY the JSON.

--- EXAMPLE OF `correct_answer` FIX ---
-   Input: `"correct_answer": "Neurovascular anatomy of the head and neck."`
-   Output: `"correct_answer": "B"` (assuming B is that option)

--- QUESTION TO POLISH ---
{question_json}
"""

# --- Robust API Wrapper ---
def call_gemini_with_retry(prompt, parsing_func, model_instance=model):
    """Calls the Gemini API with retries and exponential backoff."""
    for attempt in range(MAX_RETRIES):
        try:
            response = model_instance.generate_content(prompt)
            # The parsing function is called here to validate the response format
            return parsing_func(response.text)
        except generation_types.StopCandidateException as e:
            # Content was blocked, no point in retrying.
            print(f"    !! Attempt {attempt + 1}/{MAX_RETRIES} failed: Content blocked by safety filter. Skipping operation. {e}")
            return None
        except Exception as e:
            print(f"    !! Attempt {attempt + 1}/{MAX_RETRIES} failed: {type(e).__name__} - {e}")
            if attempt < MAX_RETRIES - 1:
                delay = INITIAL_BACKOFF_DELAY * (2 ** attempt)
                print(f"    -- Waiting for {delay} seconds before retrying...")
                time.sleep(delay)
            else:
                print("    !! Max retries reached. Failing this operation.")
                return None
    return None

# --- Review & Polish Functions ---
def is_question_valid(question_object):
    """
    Uses the AI to determine if a question is professionally relevant.
    """
    question_for_review = {"question": question_object.get("question")}
    prompt = VALIDATION_PROMPT_TEMPLATE.format(question_json=json.dumps(question_for_review, indent=2))
    
    def parse_validity(text):
        decision = text.strip().upper()
        if "VALID" in decision: return True
        if "INVALID" in decision: return False
        print(f"    -- Ambiguous response for validity: '{text}'. Defaulting to INVALID.")
        return False
        
    return call_gemini_with_retry(prompt, parse_validity)

def polish_question(question_object):
    """
    Uses the AI to polish a question, fixing correct_answer format and refining distractors.
    """
    # Ensure options are well-formed before sending, as AI might struggle with malformed ones
    if not isinstance(question_object.get('options'), dict):
        print("    -- Options are malformed, skipping polishing step 2 (distractors).")
        # Still try to fix correct_answer and explanation
        temp_prompt = f"""You are a meticulous exam editor. Your task is to correct the `correct_answer` field to be ONLY a letter (A,B,C,D) and remove curriculum references from the `explanation`. Respond with the updated JSON.
--- QUESTION TO POLISH ---
{json.dumps(question_object, indent=2)}"""
        
        def simple_parse_json(text):
            cleaned_response = text.strip().replace("```json", "").replace("```", "")
            return json.loads(cleaned_response)
        
        return call_gemini_with_retry(temp_prompt, simple_parse_json)


    prompt = POLISH_PROMPT_TEMPLATE.format(question_json=json.dumps(question_object, indent=2))
    
    def parse_polished_json(text):
        cleaned_response = text.strip().replace("```json", "").replace("```", "")
        data = json.loads(cleaned_response)
        # Add basic validation for the polished output
        if not all(k in data for k in ["question", "options", "correct_answer", "explanation"]):
            raise ValueError("Polished JSON is missing required keys.")
        return data

    return call_gemini_with_retry(prompt, parse_polished_json)

# --- State Management Function ---
def save_progress(filepath, task_metadata, all_questions, current_question_index, total_questions_in_original_file):
    """Saves the current progress to a stateful JSON file."""
    state = {
        "metadata": {
            **task_metadata,
            "last_processed_question_index": current_question_index,
            "total_questions_in_original_file": total_questions_in_original_file,
            "total_questions_kept_so_far": len(all_questions),
            "timestamp": time.time()
        },
        "questions": all_questions
    }
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=4)
    except Exception as e:
        print(f"  !! CRITICAL: Failed to save progress to {filepath}: {e}")

# --- Main Logic ---
if __name__ == "__main__":
    os.makedirs(OUTPUT_DIR_CLEAN, exist_ok=True)
    
    # Ensure input directory exists
    if not os.path.isdir(INPUT_DIR):
        print(f"Error: Input directory '{INPUT_DIR}' not found. Please create it and add your JSON files.")
        exit(1) # Exit with an error code

    for filename in os.listdir(INPUT_DIR):
        if not filename.endswith(".json"):
            continue

        input_filepath = os.path.join(INPUT_DIR, filename)
        output_filepath = os.path.join(OUTPUT_DIR_CLEAN, filename)
        
        print(f"\n{'='*30}\nProcessing file: {filename}\n{'='*30}")

        try:
            with open(input_filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            original_questions = data["questions"]
            metadata = data.get("metadata", {})
            
        except (KeyError, json.JSONDecodeError) as e:
            print(f"  !! Could not read or parse file {filename}: {e}. Skipping.")
            continue
            
        start_index = 0
        polished_questions = []
        if os.path.exists(output_filepath):
            try:
                with open(output_filepath, 'r', encoding='utf-8') as f:
                    existing_data = json.load(f)
                
                # Verify that the loaded data is for the same original file (e.g., same total_questions_in_original_file)
                # This prevents resuming a partial file if the original source file has changed
                if existing_data.get('metadata', {}).get('total_questions_in_original_file') == len(original_questions):
                    start_index = existing_data['metadata'].get('last_processed_question_index', -1) + 1
                    polished_questions = existing_data['questions']
                    print(f"  -> Resuming job. Found {len(polished_questions)} polished questions.")
                    print(f"  -> Starting review from original question index {start_index + 1}/{len(original_questions)}.")
                else:
                    print(f"  - WARNING: Original file content for {filename} seems to have changed or metadata mismatch. Starting fresh.")
                    # Optionally delete the old partial file here if you want to ensure no old data is kept
                    # os.remove(output_filepath) 
            except (json.JSONDecodeError, KeyError):
                print(f"  - WARNING: Clean file {output_filepath} is corrupt. Starting fresh.")
        
        # Reset start_index and polished_questions if any issues or starting fresh
        if start_index >= len(original_questions): # If start_index is already at or past total
             print(f"  - File '{filename}' already fully processed ({len(polished_questions)} questions). Skipping.")
             continue
        
        total_questions_in_file = len(original_questions)
        invalid_count = 0
        
        for i in range(start_index, total_questions_in_file):
            question_obj = original_questions[i]
            print(f"\n  - Reviewing original question {i + 1}/{total_questions_in_file}...")
            
            # Step 1: Validate
            is_valid = is_question_valid(question_obj)
            
            if is_valid:
                print("    -> Verdict: VALID. Sending for polishing...")
                # Step 2: Polish
                polished_obj = polish_question(question_obj)
                if polished_obj:
                    print("    -> Polishing successful.")
                    polished_questions.append(polished_obj)
                else:
                    print("    -> Polishing failed (likely API error or unfixable format). Discarding question.")
                    invalid_count += 1
            else:
                print("    -> Verdict: INVALID (curriculum-specific). Discarding question.")
                invalid_count += 1
            
            # Save progress after every single question is processed
            # Pass total_questions_in_file for accurate metadata when resuming
            save_progress(output_filepath, metadata, polished_questions, i, total_questions_in_file)
            time.sleep(1) # Be nice to the API

        print(f"\n--- Review Complete for {filename} ---")
        print(f"  - Total kept after review: {len(polished_questions)} questions")
        # Calculate total discarded *during this run* + previously discarded.
        # This count is less useful now with resumable logic, but can be derived.
        print(f"  - Total discarded in this run: {total_questions_in_file - start_index - (len(polished_questions) - (len(existing_data['questions']) if 'existing_data' in locals() else 0))}")
        
    print("\n\nAll files have been polished and reviewed.")