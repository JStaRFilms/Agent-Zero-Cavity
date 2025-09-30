import os
import google.generativeai as genai
from google.generativeai.types import generation_types
from google.api_core import exceptions
import json
import time
import sys
import argparse
from dotenv import load_dotenv

# --- Configuration ---
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

INPUT_DIR = "generated_questions"
OUTPUT_DIR_CLEAN = "generated_questions_clean"

MAX_RETRIES = 5
INITIAL_BACKOFF_DELAY = 2

# --- Gemini API Configuration ---
if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found.")
genai.configure(api_key=API_KEY)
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

A question is INVALID if it tests knowledge ABOUT the educational system (course codes, grading, objectives, university history).
A question is VALID if it tests professional knowledge (clinical procedures, anatomy, patient management, ethics).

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
def call_gemini_with_retry(prompt, parsing_func):
    """Calls the Gemini API with intelligent retries for different error types."""
    for attempt in range(MAX_RETRIES):
        try:
            response = model.generate_content(prompt)
            return parsing_func(response.text)
        except exceptions.ResourceExhausted as e:
            error_message = str(e).lower()
            if "per day" in error_message or "quota" in error_message:
                print("\nFATAL ERROR: Daily or total quota exceeded. The script cannot continue.")
                sys.exit(1)
            else:
                print(f"    !! Rate limit hit (Attempt {attempt + 1}/{MAX_RETRIES}). Retrying...")
                delay = INITIAL_BACKOFF_DELAY * (2 ** attempt)
                time.sleep(delay)
        except Exception as e:
            print(f"    !! General Error (Attempt {attempt + 1}/{MAX_RETRIES}): {type(e).__name__} - {e}")
            if attempt < MAX_RETRIES - 1:
                delay = INITIAL_BACKOFF_DELAY * (2 ** attempt)
                time.sleep(delay)
            else:
                print("    !! Max retries reached. Failing this operation.")
                return None
    return None

# --- Review & Polish Functions ---
def is_question_valid(question_object):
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
    prompt = POLISH_PROMPT_TEMPLATE.format(question_json=json.dumps(question_object, indent=2))
    def parse_polished_json(text):
        cleaned_response = text.strip().replace("```json", "").replace("```", "")
        data = json.loads(cleaned_response)
        if not all(k in data for k in ["question", "options", "correct_answer", "explanation"]):
            raise ValueError("Polished JSON is missing required keys.")
        return data
    return call_gemini_with_retry(prompt, parse_polished_json)

# --- State Management Function ---
def save_progress(filepath, task_metadata, all_questions, current_question_index, total_questions_in_original_file):
    state = {
        "metadata": {**task_metadata, "last_processed_question_index": current_question_index, "total_questions_in_original_file": total_questions_in_original_file},
        "questions": all_questions
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=4)

# --- Main Logic ---
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="A robust script to review, polish, and validate generated question files.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        '--mode', type=str, choices=['full', 'validate', 'polish'], default='full',
        help="""Operation mode:
'full'     (default): Performs both validation and polishing.
'validate' : Performs ONLY the VALID/INVALID check.
'polish'   : Performs ONLY the polishing step on already processed files."""
    )
    parser.add_argument(
        '--file', type=str, default=None,
        help="Specify a single JSON file to process. If omitted, processes all files in the directory."
    )
    args = parser.parse_args()
    print(f"--- Starting Polish & Review Script ---\nMode: '{args.mode}'")

    os.makedirs(OUTPUT_DIR_CLEAN, exist_ok=True)
    
    input_dir = INPUT_DIR
    if args.mode == 'polish':
        input_dir = OUTPUT_DIR_CLEAN
        print(f"NOTE: Polish mode will read from '{OUTPUT_DIR_CLEAN}' and overwrite files in place.")

    if not os.path.isdir(input_dir):
        print(f"Error: Input directory '{input_dir}' not found. Exiting.")
        sys.exit(1)

    files_to_process = []
    if args.file:
        if not os.path.exists(os.path.join(input_dir, args.file)):
            print(f"Error: The specified file '{args.file}' was not found in '{input_dir}'.")
            sys.exit(1)
        files_to_process.append(args.file)
        print(f"Targeting single file: {args.file}")
    else:
        files_to_process = [f for f in os.listdir(input_dir) if f.endswith(".json")]
        print(f"Targeting all {len(files_to_process)} JSON files in '{input_dir}'.")

    for filename in files_to_process:
        input_filepath = os.path.join(input_dir, filename)
        output_filepath = os.path.join(OUTPUT_DIR_CLEAN, filename)
        
        print(f"\n{'='*30}\nProcessing file: {filename}\n{'='*30}")

        try:
            with open(input_filepath, 'r', encoding='utf-8') as f: data = json.load(f)
            original_questions = data["questions"]
            metadata = data.get("metadata", {})
        except (KeyError, json.JSONDecodeError) as e:
            print(f"  !! Could not read or parse file {filename}: {e}. Skipping.")
            continue
            
        start_index = 0
        polished_questions = []
        if os.path.exists(output_filepath):
            try:
                with open(output_filepath, 'r', encoding='utf-8') as f: existing_data = json.load(f)
                if existing_data.get('metadata', {}).get('total_questions_in_original_file') == len(original_questions):
                    start_index = existing_data['metadata'].get('last_processed_question_index', -1) + 1
                    polished_questions = existing_data['questions']
                    print(f"  -> Resuming job. Found {len(polished_questions)} polished questions.")
                    print(f"  -> Starting review from original question index {start_index + 1}/{len(original_questions)}.")
                else:
                    print(f"  - WARNING: Original file content for {filename} differs from saved state. Starting fresh.")
            except (json.JSONDecodeError, KeyError):
                print(f"  - WARNING: Clean file {output_filepath} is corrupt. Starting fresh.")
        
        total_questions_in_file = len(original_questions)
        
        if start_index >= total_questions_in_file:
             print(f"  - File '{filename}' already fully processed. Skipping.")
             continue

        for i in range(start_index, total_questions_in_file):
            question_obj = original_questions[i]
            print(f"\n  - Processing original question {i + 1}/{total_questions_in_file}...")
            
            processed_question = None
            if args.mode == 'validate':
                if is_question_valid(question_obj): processed_question = question_obj
            elif args.mode == 'polish':
                print("    -> Polishing question...")
                processed_question = polish_question(question_obj)
            else: # Full mode
                if is_question_valid(question_obj):
                    print("    -> Verdict: VALID. Sending for polishing...")
                    processed_question = polish_question(question_obj)
                else:
                    print("    -> Verdict: INVALID. Discarding.")

            if processed_question:
                print("    -> Success. Adding to clean list.")
                polished_questions.append(processed_question)

            save_progress(output_filepath, metadata, polished_questions, i, total_questions_in_file)
            time.sleep(1.5)

        print(f"\n--- Review Complete for {filename} ---")
        print(f"  - Total kept after review: {len(polished_questions)} questions")
        print(f"  - Total discarded from original file: {total_questions_in_file - len(polished_questions)}")
        
    print("\n\nAll targeted files have been processed.")