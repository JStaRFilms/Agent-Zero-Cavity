import os
import google.generativeai as genai
from pypdf import PdfReader
import json
import time
from dotenv import load_dotenv

# --- Configuration ---
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

CURRICULUM_DIR = "/root/workspace/curriculum_documents"  # Change if your folder name is different
OUTPUT_DIR = "/root/workspace/generated_questions"
QUESTIONS_PER_TOPIC_LEVEL = 100

# --- V4 Strategy Configuration ---
QUESTIONS_PER_CHUNK = 4 # A good balance
CHUNK_SIZE = 8000
CHUNK_OVERLAP = 400

# --- (Gemini API Configuration - Unchanged) ---
if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Please set it in your .env file.")
genai.configure(api_key=API_KEY)
generation_config = {"temperature": 0.7, "top_p": 1, "top_k": 1}
safety_settings = [...] # Your safety settings here
model = genai.GenerativeModel('gemini-pro', generation_config=generation_config, safety_settings=safety_settings)


# --- (Helper Functions: extract_text_from_pdf, chunk_text, is_chunk_relevant - Unchanged) ---
def extract_text_from_pdf(pdf_path):
    # ... code from previous version ...
def chunk_text(text, chunk_size, chunk_overlap):
    # ... code from previous version ...
def is_chunk_relevant(text_chunk, topic_name):
    # ... code from previous version ...


# --- V4 Main Generation Function with Persona Prompting ---
def generate_mcq_from_chunk(text_chunk, topic_name, level, num_questions):
    """Generates MCQs with persona-based difficulty."""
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
    try:
        response = model.generate_content(prompt)
        cleaned_response = response.text.strip().replace("```json", "").replace("```", "")
        return json.loads(cleaned_response)
    except Exception as e:
        print(f"  !! Error during generation or JSON parsing: {e}")
        return None


# --- V4 Main Logic ---
if __name__ == "__main__":
    generation_tasks = [
        {"topic": "Dentistry", "level": "Level_12-13_Foundational", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]},
        {"topic": "Dentistry", "level": "Level_14-15_Application", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]},
        {"topic": "Dentistry", "level": "Level_16-17_Synthesis", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]},
        {"topic": "Dental Technology", "level": "All_Levels", "files": ["Technologist_j8e1db42d2e3079184fcc82439baa1106.pdf", "Technologist_t0cc628fd7b3da864412df3cf2a2b3bb3.pdf"]},
        {"topic": "Dental Therapy", "level": "All_Levels", "files": ["Dentistry_nccdcaf498bb81317e9958d0821cbabec.pdf", "Dentistry_Jc17da1b8d96773f46143848ba7336d24.pdf"]}
    ]

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for task in generation_tasks:
        topic, level, filenames = task["topic"], task["level"], task["files"]
        print(f"\n{'='*25}\nStarting Task: {topic} - {level}\n{'='*25}")
        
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
        print(f"  - Text split into {len(text_chunks)} chunks.")
        
        all_questions_for_task = []
        for i, chunk in enumerate(text_chunks):
            if len(all_questions_for_task) >= QUESTIONS_PER_TOPIC_LEVEL:
                print("  - Reached target question count for this task. Moving on.")
                break
            
            print(f"\n  - Processing chunk {i+1}/{len(text_chunks)}...")
            if not is_chunk_relevant(chunk, topic):
                time.sleep(1)
                continue
            
            # Pass the 'level' to the generation function
            generated_data = generate_mcq_from_chunk(chunk, topic, level, QUESTIONS_PER_CHUNK)
            
            if generated_data and "questions" in generated_data:
                questions = generated_data["questions"]
                all_questions_for_task.extend(questions)
                print(f"    -> Generated {len(questions)} questions. Total for task: {len(all_questions_for_task)}")
            
            time.sleep(2)

        if all_questions_for_task:
            output_filename = os.path.join(OUTPUT_DIR, f"{topic.replace(' ', '_')}_{level}_questions.json")
            with open(output_filename, "w", encoding="utf-8") as f:
                json.dump(all_questions_for_task, f, indent=4)
            print(f"\n  - Successfully saved {len(all_questions_for_task)} questions to {output_filename}")

    print("\n\nAll generation tasks completed.")