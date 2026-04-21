import argparse
import json
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from schemas.expensecodes_schema import EXPENSECODES_RESPONSE_SCHEMA


def extract_expensecodes(pdf_path: str, output_path: str):
    """
    Sends a raw PDF file to Gemini to extract expense codes using the dedicated schema and prompt.
    """
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

    print(f"[ExpenseCodes] Uploading {pdf_path} to Gemini API...")
    uploaded_file = None
    try:
        uploaded_file = client.files.upload(path=pdf_path)
        print(f"[ExpenseCodes] File uploaded. URI: {uploaded_file.uri}")

        def get_state(f):
            state = f.state
            return state.name if hasattr(state, 'name') else str(state)

        while get_state(uploaded_file) == "PROCESSING":
            print("[ExpenseCodes] Processing file...", end="\r")
            time.sleep(2)
            uploaded_file = client.files.get(name=uploaded_file.name)

        if get_state(uploaded_file) == "FAILED":
            print("[ExpenseCodes] Error: The file processing failed on the API side.")
            return

    except Exception as e:
        print(f"[ExpenseCodes] Failed to upload the file: {e}")
        return

    # Load the specific system prompt
    prompt_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "expensecodes_prompt.txt")
    with open(prompt_path, "r", encoding="utf-8") as f:
        system_instruction = f.read()

    print("[ExpenseCodes] Initiating Gemini API generation call...")
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[
                types.Part.from_uri(
                    file_uri=uploaded_file.uri,
                    mime_type=uploaded_file.mime_type,
                )
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=EXPENSECODES_RESPONSE_SCHEMA,
                system_instruction=system_instruction,
                temperature=0.0,
                max_output_tokens=65536
            ),
        )

        raw = response.text
        print(f"[ExpenseCodes] Response length: {len(raw)} characters")

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            print(f"[ExpenseCodes] Warning: JSON truncated at char {e.pos}. Attempting repair...")
            repaired = raw[:e.pos]
            if repaired.count('"') % 2 != 0:
                last_quote = repaired.rfind('"')
                repaired = repaired[:last_quote + 1]
            open_braces = repaired.count('{') - repaired.count('}')
            open_brackets = repaired.count('[') - repaired.count(']')
            repaired = repaired.rstrip().rstrip(',')
            repaired += ']' * open_brackets + '}' * open_braces
            try:
                data = json.loads(repaired)
                print("[ExpenseCodes] JSON repair successful! (some data at the end may be missing)")
            except json.JSONDecodeError:
                print(f"[ExpenseCodes] Error: JSON repair failed. Saving raw response to {output_path}.raw")
                with open(output_path + '.raw', 'w', encoding='utf-8') as f:
                    f.write(raw)
                raise

        # Post-process: fix expenseClassCodes
        expense_fixes = 0
        for expense in data.get("expenses", []):
            expense_id = expense.get("expenseId", "")
            expected_class = expense_id[:2] if len(expense_id) >= 2 else expense_id
            actual_class = expense.get("expenseClassCode", "")
            if actual_class != expected_class:
                print(f"  Fixing expenseClassCode: '{actual_class}' -> '{expected_class}' (expenseId: {expense_id})")
                expense["expenseClassCode"] = expected_class
                expense_fixes += 1

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        expenses_count = len(data.get("expenses", []))
        if expense_fixes:
            print(f"Post-processing: fixed {expense_fixes} expenseClassCode value(s).")
        print(f"[ExpenseCodes] Extraction successful! {expenses_count} expenses.")
        print(f"[ExpenseCodes] Output written to {output_path}")

    except Exception as e:
        print(f"[ExpenseCodes] Error during Gemini generation: {e}")

    finally:
        if uploaded_file and hasattr(uploaded_file, 'name') and uploaded_file.name:
            try:
                print("[ExpenseCodes] Cleaning up file from API server...")
                client.files.delete(name=uploaded_file.name)
            except Exception as e:
                print(f"[ExpenseCodes] Warning: Failed to delete file {uploaded_file.name} from server: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Extract expense codes from ESPA funding call PDFs using Gemini (dedicated extractor)."
    )
    parser.add_argument("--input", required=True, help="Path to the input PDF file")
    parser.add_argument("--output", required=True, help="Path to save the extracted expense codes JSON file")
    args = parser.parse_args()

    load_dotenv()

    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY environment variable is not set. Please set it in a .env file.")
        return

    if not os.path.exists(args.input):
        print(f"Error: The input file {args.input} does not exist.")
        return

    extract_expensecodes(args.input, args.output)


if __name__ == "__main__":
    main()
