import argparse
import json
import os
import sys
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from schemas.kadcodes_schema import KADCODES_RESPONSE_SCHEMA


def extract_kadcodes(pdf_path: str, output_path: str):
    """
    Sends a raw PDF file to Gemini to extract KAD codes using the dedicated KadCodes schema and prompt.
    """
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

    print(f"[KadCodes] Uploading {pdf_path} to Gemini API...")
    uploaded_file = None
    try:
        uploaded_file = client.files.upload(path=pdf_path)
        print(f"[KadCodes] File uploaded. URI: {uploaded_file.uri}")

        def get_state(f):
            state = f.state
            return state.name if hasattr(state, 'name') else str(state)

        while get_state(uploaded_file) == "PROCESSING":
            print("[KadCodes] Processing file...", end="\r")
            time.sleep(2)
            uploaded_file = client.files.get(name=uploaded_file.name)

        if get_state(uploaded_file) == "FAILED":
            print("[KadCodes] Error: The file processing failed on the API side.")
            return

    except Exception as e:
        print(f"[KadCodes] Failed to upload the file: {e}")
        return

    # Load the kadcodes-specific system prompt
    prompt_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "kadcodes_prompt.txt")
    with open(prompt_path, "r", encoding="utf-8") as f:
        system_instruction = f.read()

    print("[KadCodes] Initiating Gemini API generation call...")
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
                response_schema=KADCODES_RESPONSE_SCHEMA,
                system_instruction=system_instruction,
                temperature=0.0,
                max_output_tokens=65536
            ),
        )

        raw = response.text
        print(f"[KadCodes] Response length: {len(raw)} characters")

        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, ValueError) as e:
            print(f"[KadCodes] Warning: JSON load failed ({type(e).__name__}) at pos {getattr(e, 'pos', 'unknown')}. Attempting repair...", file=sys.stderr, flush=True)
            
            # Determine repair position
            pos = getattr(e, 'pos', len(raw))
            repaired = raw[:pos]
            
            # Handle unterminated strings
            if repaired.count('"') % 2 != 0:
                last_quote = repaired.rfind('"')
                if last_quote != -1:
                    repaired = repaired[:last_quote]
            
            # Clean up trailing comma or partial content
            repaired = repaired.rstrip()
            if repaired.endswith(','):
                repaired = repaired[:-1]
            elif repaired.endswith(':'):
                # Truncated after a key, remove the key too
                last_quote = repaired.rfind('"')
                if last_quote != -1:
                    repaired = repaired[:last_quote].rstrip()
                    if repaired.endswith(','):
                        repaired = repaired[:-1]

            open_braces = repaired.count('{') - repaired.count('}')
            open_brackets = repaired.count('[') - repaired.count(']')
            repaired += ']' * max(0, open_brackets) + '}' * max(0, open_braces)
            
            try:
                data = json.loads(repaired)
                print("[KadCodes] JSON repair successful! (some data at the end may be missing)", file=sys.stderr, flush=True)
            except Exception as repair_e:
                print(f"[KadCodes] Error: JSON repair failed: {repair_e}", file=sys.stderr, flush=True)
                print(f"[KadCodes] Raw response (last 100 chars): {raw[-100:]!r}", file=sys.stderr, flush=True)
                # Save for inspection
                raw_debug_path = output_path + ".raw"
                with open(raw_debug_path, 'w', encoding='utf-8') as f:
                    f.write(raw)
                print(f"[KadCodes] Saved raw response to {raw_debug_path}", file=sys.stderr, flush=True)
                raise e

        # Post-process: deduplicate and sort
        if "kadCodes" in data:
            data["kadCodes"] = sorted(set(data["kadCodes"]))
        if "excludedKadCodes" in data:
            data["excludedKadCodes"] = sorted(set(data["excludedKadCodes"]))

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        kad_count = len(data.get("kadCodes", []))
        excluded_count = len(data.get("excludedKadCodes", []))
        print(f"[KadCodes] Extraction successful! {kad_count} KAD codes, {excluded_count} excluded codes.")
        print(f"[KadCodes] Output written to {output_path}")

    except Exception as e:
        print(f"[KadCodes] Error during Gemini generation: {e}")

    finally:
        if uploaded_file and hasattr(uploaded_file, 'name') and uploaded_file.name:
            try:
                print("[KadCodes] Cleaning up file from API server...")
                client.files.delete(name=uploaded_file.name)
            except Exception as e:
                print(f"[KadCodes] Warning: Failed to delete file {uploaded_file.name} from server: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Extract KAD codes from ESPA funding call PDFs using Gemini (dedicated extractor)."
    )
    parser.add_argument("--input", required=True, help="Path to the input PDF file")
    parser.add_argument("--output", required=True, help="Path to save the extracted KAD codes JSON file")
    args = parser.parse_args()

    load_dotenv()

    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY environment variable is not set. Please set it in a .env file.")
        return
