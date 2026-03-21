import argparse
import json
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from response_schema import RESPONSE_SCHEMA, VALID_REGIONS

def _normalize_region(region: str) -> str:
    """Best-effort match a region string to the canonical VALID_REGIONS list."""
    # Exact match first
    if region in VALID_REGIONS:
        return region
    # Case-insensitive match
    upper = region.strip().upper()
    for valid in VALID_REGIONS:
        if upper == valid.upper():
            return valid
    # Substring match (e.g. "ΑΝ. ΜΑΚΕΔΟΝΙΑ" -> "ΑΝΑΤΟΛΙΚΗ ΜΑΚΕΔΟΝΙΑ, ΘΡΑΚΗ")
    for valid in VALID_REGIONS:
        # Check if all words in the input appear in a valid region
        words = upper.split()
        if all(w in valid.upper() for w in words):
            return valid
    # No match found, return as-is
    print(f"  Warning: region '{region}' not in VALID_REGIONS, keeping as-is.")
    return region


def _normalize_region_list(regions: list) -> list:
    """Normalize and sort a list of region codes for consistency."""
    normalized = list(dict.fromkeys(_normalize_region(r) for r in regions))  # dedupe, preserve order
    normalized.sort()  # alphabetical for determinism
    return normalized


def post_process_regions(data: dict) -> int:
    """Normalize and sort all region code arrays. Returns number of changes made."""
    fixes = 0

    # Top-level regionCodes
    if "regionCodes" in data:
        original = data["regionCodes"]
        data["regionCodes"] = _normalize_region_list(original)
        if data["regionCodes"] != original:
            fixes += 1

    # investmentAmounts -> regionCodeEntities
    for item in data.get("investmentAmounts", []):
        if "regionCodeEntities" in item:
            original = item["regionCodeEntities"]
            item["regionCodeEntities"] = _normalize_region_list(original)
            if item["regionCodeEntities"] != original:
                fixes += 1

    # supportRates -> regionCodeEntities
    for item in data.get("supportRates", []):
        if "regionCodeEntities" in item:
            original = item["regionCodeEntities"]
            item["regionCodeEntities"] = _normalize_region_list(original)
            if item["regionCodeEntities"] != original:
                fixes += 1

    return fixes


def analyze_espa_call_pdf(pdf_path: str, output_path: str):
    """
    Sends a raw PDF file directly to Gemini to extract structured JSON based on RESPONSE_SCHEMA.
    """
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    
    print(f"Uploading {pdf_path} directly to Gemini API...")
    uploaded_file = None
    try:
        # Upload the file using the File API
        uploaded_file = client.files.upload(path=pdf_path)
        print(f"File uploaded. URI: {uploaded_file.uri}")
        
        # We need to ensure the document is processed by checking its state
        # The state can be a string or an enum depending on SDK version
        def get_state(f):
            state = f.state
            return state.name if hasattr(state, 'name') else str(state)
        
        while get_state(uploaded_file) == "PROCESSING":
            print("Processing file...", end="\r")
            time.sleep(2)
            uploaded_file = client.files.get(name=uploaded_file.name)
            
        if get_state(uploaded_file) == "FAILED":
            print("Error: The file processing failed on the API side.")
            return

    except Exception as e:
        print(f"Failed to upload the file: {e}")
        return

    # Add extra prompt instructions to ignore lengthy legal preambles since we
    # cannot heuristically trim the binary PDF file before passing it in.
    system_instruction = (
        "You are an expert grant writer and data analyst specializing in Greek funding proposals "
        "and programs (like ESPA). Your task is to extract exact data fields from the provided "
        "Greek bureaucratic PDF document according to the required schema.\n\n"
        "Instructions:\n"
        "- IGNORE any standard legal preambles at the beginning of the document (e.g., text preceding "
        "keywords like 'Αποφασίζουμε' or 'Προκηρύσσουμε'). Start extracting from the core call text.\n"
        "- Extract all required fields accurately based strictly on the provided document.\n"
        "- Read tables and formatting carefully to map investment tiers and expenses accurately.\n"
        "- If a field is genuinely not mentioned or cannot be inferred with certainty, return null "
        "or an empty value (e.g., empty string or empty array) based on the schema type.\n"
        "- Do not invent, hallucinate, or assume information.\n"
        "- Dates should be formatted as expected (e.g., YYYY-MM-DD) if identifiable.\n"
        "- For expenses, the expenseClassCode must be the two leftmost digits of the expenseId. "
        "For example, if expenseId is '02.22', expenseClassCode must be '02'.\n"
        "- For regionCodes and regionCodeEntities, you MUST use EXACTLY the region names from the "
        "allowed enum values in the schema. Map any region mentioned in the document to the closest "
        "matching enum value. Always list regions in alphabetical order.\n"
        "- Be consistent: if a support rate applies to the same regions as another, use the exact "
        "same regionCodeEntities list.\n"
        "- For kadCodes, preserve the EXACT format from the document including ALL dots and digits. "
        "For example, '10.71.11.01' must remain '10.71.11.01' — do NOT truncate, round, or remove "
        "any part of the code.\n"
        "- The output must follow the strictly enforced JSON schema provided."
    )
    
    print("Initiating Gemini API generation call...")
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
                response_schema=RESPONSE_SCHEMA,
                system_instruction=system_instruction,
                temperature=0.0,  # Lowest temperature for deterministic data extraction
                max_output_tokens=65536  # Prevent truncation on large outputs
            ),
        )
        
        # Parse and post-process the response
        raw = response.text
        print(f"Response length: {len(raw)} characters")
        
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            print(f"Warning: JSON truncated at char {e.pos}. Attempting repair...")
            # Try to repair truncated JSON by closing open structures
            repaired = raw[:e.pos]
            # Remove any trailing incomplete string
            if repaired.count('"') % 2 != 0:
                # Find last complete quote and trim
                last_quote = repaired.rfind('"')
                repaired = repaired[:last_quote + 1]
            # Close any open arrays and objects
            open_braces = repaired.count('{') - repaired.count('}')
            open_brackets = repaired.count('[') - repaired.count(']')
            # Strip trailing comma if present
            repaired = repaired.rstrip().rstrip(',')
            repaired += ']' * open_brackets + '}' * open_braces
            try:
                data = json.loads(repaired)
                print("JSON repair successful! (some data at the end may be missing)")
            except json.JSONDecodeError:
                print(f"Error: JSON repair failed. Saving raw response to {output_path}.raw for inspection.")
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

        # Normalize and sort all region code arrays for consistency
        region_fixes = post_process_regions(data)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            
        if expense_fixes:
            print(f"Post-processing: fixed {expense_fixes} expenseClassCode value(s).")
        if region_fixes:
            print(f"Post-processing: normalized/sorted {region_fixes} region code array(s).")
        print(f"Extraction successful! JSON data written to {output_path}")
        
    except Exception as e:
        print(f"Error during Gemini generation: {e}")
        
    finally:
        # Clean up the file from the Google API server
        if uploaded_file and hasattr(uploaded_file, 'name') and uploaded_file.name:
            try:
                print("Cleaning up file from API server...")
                client.files.delete(name=uploaded_file.name)
            except Exception as e:
                print(f"Warning: Failed to delete file {uploaded_file.name} from server: {e}")

def main():
    parser = argparse.ArgumentParser(description="Extract structured JSON data directly from ESPA funding call PDFs using Gemini.")
    parser.add_argument("--input", required=True, help="Path to the input PDF file")
    parser.add_argument("--output", required=True, help="Path to save the extracted JSON file")
    args = parser.parse_args()
    
    load_dotenv()
    
    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY environment variable is not set. Please set it in a .env file.")
        return
        
    if not os.path.exists(args.input):
        print(f"Error: The input file {args.input} does not exist.")
        return
        
    analyze_espa_call_pdf(args.input, args.output)

if __name__ == "__main__":
    main()
