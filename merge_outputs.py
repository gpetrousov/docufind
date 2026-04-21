import argparse
import json
import sys


def merge(main_path: str, kadcodes_path: str, expensecodes_path: str, output_path: str):
    """
    Merge the KadCodes and ExpenseCodes extraction results back into the main extractor output.
    """
    with open(main_path, 'r', encoding='utf-8') as f:
        main_data = json.load(f)

    with open(kadcodes_path, 'r', encoding='utf-8') as f:
        kad_data = json.load(f)
        
    with open(expensecodes_path, 'r', encoding='utf-8') as f:
        expense_data = json.load(f)

    # Merge kadCodes into the main output
    main_data["kadCodes"] = kad_data.get("kadCodes", [])

    # Optionally preserve excluded codes and notes as extra fields
    excluded = kad_data.get("excludedKadCodes", [])
    notes = kad_data.get("kadCodeNotes")
    if excluded:
        main_data["excludedKadCodes"] = excluded
    if notes:
        main_data["kadCodeNotes"] = notes

    # Merge expenses into the main output
    main_data["expenses"] = expense_data.get("expenses", [])

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(main_data, f, ensure_ascii=False, indent=2)

    print(f"Merged {len(main_data['kadCodes'])} KAD codes into {output_path}")
    if excluded:
        print(f"  ({len(excluded)} excluded KAD codes also included)")
    print(f"Merged {len(main_data.get('expenses', []))} expenses into {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Merge supplemental extractor outputs into the main ESPA extractor output."
    )
    parser.add_argument("--main", required=True, help="Path to the main extractor JSON output")
    parser.add_argument("--kadcodes", required=True, help="Path to the KadCodes extractor JSON output")
    parser.add_argument("--expensecodes", required=True, help="Path to the ExpenseCodes extractor JSON output")
    parser.add_argument("--output", required=True, help="Path to save the merged JSON output")
    args = parser.parse_args()

    for path in [args.main, args.kadcodes, args.expensecodes]:
        try:
            with open(path, 'r', encoding='utf-8') as f:
                json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            print(f"Error reading {path}: {e}", file=sys.stderr)
            sys.exit(1)

    merge(args.main, args.kadcodes, args.expensecodes, args.output)


if __name__ == "__main__":
    main()
