import os
import google.generativeai as genai
from pypdf import PdfReader

# --- Configuration --- #
API_KEY = "YOUR_GEMINI_API_KEY"  # User needs to replace this with their actual API key
CURRICULUM_DIR = "/root/workspace/curriculum_documents"
OUTPUT_DIR = "/root/workspace/generated_questions"
QUESTIONS_PER_TOPIC = 100

# Configure Gemini API
genai.configure(api_key=API_KEY)
model = genai.GenerativeModel('gemini-pro')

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

def generate_mcq(topic_text, topic_name, num_questions):
    """Generates multiple-choice questions using the Gemini API."""
    print(f"\nGenerating {num_questions} questions for {topic_name}...")
    prompt = f"""Based on the following text about {topic_name}, generate {num_questions} multiple-choice questions. Each question should have 4 options (A, B, C, D) and clearly indicate the correct answer. Ensure the questions are relevant to a complete syllabus for {topic_name}. Format the output as follows:

Question 1: [Question text]?
A) Option A
B) Option B
C) Option C
D) Option D
Correct Answer: [Correct Option Letter]

[Provide the text here]:
{topic_text}
"""
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        print(f"Error generating questions for {topic_name}: {e}")
        return None

# --- Main Logic --- #
if __name__ == "__main__":
    # Map filenames to topics
    topic_files = {
        "Dental Technology": [
            "t0cc628fd7b3da864412df3cf2a2b3bb3.pdf",
            "j8e1db42d2e3079184fcc82439baa1106.pdf"
        ],
        "Dental Therapy": [
            "Jc17da1b8d96773f46143848ba7336d24.pdf"
        ],
        "General Dentistry": [
            "FAMILYDENTISTRY-RESIDENCYTRAININGCURRICULUMANDHANDBOOK.pdf",
            "Dentistry Students Handbook 24.pdf",
            "copy-of-guideline-on-minimum-standard-red-book.pdf"
        ]
    }

    for topic, filenames in topic_files.items():
        combined_text = ""
        print(f"Processing topic: {topic}")
        for filename in filenames:
            pdf_path = os.path.join(CURRICULUM_DIR, filename)
            if os.path.exists(pdf_path):
                print(f"  Extracting text from: {filename}")
                combined_text += extract_text_from_pdf(pdf_path)
            else:
                print(f"  Warning: File not found: {pdf_path}")

        if combined_text:
            questions = generate_mcq(combined_text, topic, QUESTIONS_PER_TOPIC)
            if questions:
                output_filename = os.path.join(OUTPUT_DIR, f"{topic.replace(' ', '_')}_questions.md")
                with open(output_filename, "w", encoding="utf-8") as f:
                    f.write(questions)
                print(f"Successfully generated and saved questions for {topic} to {output_filename}")
            else:
                print(f"Failed to generate questions for {topic}.")
        else:
            print(f"No text extracted for {topic}. Skipping question generation.")

    print("\nQuestion generation process completed.")
