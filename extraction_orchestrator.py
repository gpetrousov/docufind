import argparse
import os
import sys
from dotenv import load_dotenv

from extractor import analyze_espa_call_pdf
from expensecodes_extractor import extract_expensecodes
from kadcodes_extractor import extract_kadcodes
from merge_outputs import merge


def main():
    parser = argparse.ArgumentParser(description="Orchestrate all extractors and merge the results.")
    parser.add_argument("input_file", help="Path to the input PDF file")
    
    args = parser.parse_args()
    input_file = os.path.abspath(args.input_file)
    
    if not os.path.exists(input_file):
        print(f"Error: file not found: {input_file}", file=sys.stderr)
        sys.exit(1)
        
    load_dotenv()
    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY environment variable is not set. Please set it in a .env file.", file=sys.stderr)
        sys.exit(1)

    input_dir = os.path.dirname(input_file)
    
    output_main = os.path.join(input_dir, "output_main.json")
    output_expenses = os.path.join(input_dir, "output_expenses.json")
    output_kadcodes = os.path.join(input_dir, "output_kadcodes.json")
    output_merge = os.path.join(input_dir, "output_merge.json")
    
    print("\n=== Running Main Extractor ===")
    analyze_espa_call_pdf(input_file, output_main)
    
    print("\n=== Running ExpenseCodes Extractor ===")
    extract_expensecodes(input_file, output_expenses)
    
    print("\n=== Running KadCodes Extractor ===")
    extract_kadcodes(input_file, output_kadcodes)
    
    print("\n=== Merging Outputs ===")
    try:
        merge(output_main, output_kadcodes, output_expenses, output_merge)
        print("\n=== Orchestration Complete! ===")
        print(f"Merged output saved to: {output_merge}")
    except Exception as e:
        print(f"Error during merge: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
