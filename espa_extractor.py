#!/usr/bin/env python3
"""
ESPA Funding Call Extractor
===========================

This CLI application extracts text from Greek bureaucratic PDF documents (ESPA funding calls),
heuristically trims the legal preamble, and uses an LLM to reliably extract data
into a strictly enforced JSON structure.

Requirements Snippet:
```
# requirements.txt
PyMuPDF>=1.23.0
litellm>=1.20.0
instructor>=0.10.0
pydantic>=2.0.0
python-dotenv>=1.0.0
```

Setup & Usage:
1. Install dependencies.
2. Create a `.env` file with your credentials (e.g., `AZURE_API_KEY`, `AZURE_API_BASE`, `AZURE_API_VERSION`).
3. Run the script:
   `python espa_extractor.py --input path/to/document.pdf --output path/to/output.json`
"""

import argparse
import sys
from typing import List, Optional
from datetime import date
from dotenv import load_dotenv

import fitz  # PyMuPDF
import litellm
import instructor
from pydantic import BaseModel, ConfigDict


# ============================================================================
# Pydantic Model Definitions
# ============================================================================

class Expense(BaseModel):
    expenseId: str
    category: str
    subcategory: str
    description: Optional[str] = None
    maxAmount: Optional[float] = None
    expenseClassCode: str

class Law(BaseModel):
    lawCode: str

class SupportRateLaw(BaseModel):
    lawCode: str

class SupportRate(BaseModel):
    companySizes: List[str]
    laws: List[SupportRateLaw]
    regionCodeEntities: List[str]
    percentage: float
    expenseIds: List[str]

class InvestmentAmount(BaseModel):
    companySizes: List[str]
    regionCodeEntities: List[str]
    minInvestmentAmount: Optional[float] = None
    maxInvestmentAmount: Optional[float] = None

class ESPAFundingCall(BaseModel):
    # Enforces proper serialization for JSON
    model_config = ConfigDict(populate_by_name=True)

    code: str
    title: str
    description: str
    fundingSourceCode: str
    subsidyTypeCodes: List[str]
    startOfSubmission: date
    startOfSubmissionText: str
    endOfSubmission: date
    endOfSubmissionText: str
    maxRequestPerAFM: int
    minFundingAmount: float
    maxFundingAmount: float
    companySizeCodes: List[str]
    legalFormCodes: List[str]
    companyTypeCodes: List[str]
    regionCodes: List[str]
    kadCodes: List[str]
    investmentAmounts: List[InvestmentAmount]
    supportRates: List[SupportRate]
    expenses: List[Expense]
    laws: List[Law]


# ============================================================================
# PDF Extraction Logic
# ============================================================================

def extract_and_trim_pdf(pdf_path: str) -> str:
    """
    Extracts text from the provided PDF path and applies heuristic trimming.
    
    Trimming looks for the words 'Αποφασίζουμε' or 'ΠΡΟΚΗΡΥΣΣΟΥΜΕ' and slices
    the string to remove the preceding preamble.
    """
    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        print(f"Error opening PDF: {e}", file=sys.stderr)
        sys.exit(1)
        
    pages_text = []
    for page in doc:
        # get_text() automatically handles UTF-8 extraction
        pages_text.append(page.get_text())
        
    full_text = "\n".join(pages_text)
    
    # Heuristic: Find first occurrence of 'Αποφασίζουμε' or 'ΠΡΟΚΗΡΥΣΣΟΥΜΕ'
    idx1 = full_text.find("Αποφασίζουμε")
    idx2 = full_text.find("ΠΡΟΚΗΡΥΣΣΟΥΜΕ")
    
    indices = [idx for idx in (idx1, idx2) if idx != -1]
    
    if indices:
        first_occurrence = min(indices)
        print(f"Found preamble split keyword at index {first_occurrence}. Trimming...", file=sys.stderr)
        full_text = full_text[first_occurrence:]
    else:
        print("Preamble split keyword not found. Using full PDF text.", file=sys.stderr)
        
    return full_text


# ============================================================================
# LLM Extraction Logic
# ============================================================================

def extract_data_via_llm(text: str, model_name: str) -> ESPAFundingCall:
    """
    Processes the extracted text using an LLM router (LiteLLM) and structural
    enforcement (Instructor + Pydantic).
    """
    # Initialize instructor with litellm router
    client = instructor.from_litellm(litellm.completion)
    
    system_prompt = (
        "You are an expert grant writer and data analyst specializing in Greek funding proposals (ESPA). "
        "Your task is to accurately extract bureaucratic funding call parameters strictly based on the provided text. "
        "Return null (or None) for any fields that are genuinely not mentioned in the text. "
        "Be extremely precise, follow the requested JSON schema accurately, and do not hallucinate information."
    )
    
    print(f"Sending data to LLM (Model: {model_name}) using Instructor. This may take a moment...", file=sys.stderr)
    
    try:
        response = client.chat.completions.create(
            model=model_name,
            response_model=ESPAFundingCall,
            max_retries=2,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Extract the required data from the following funding call document:\n\n{text}"}
            ]
        )
        return response
    except Exception as e:
        print(f"LLM extraction failed: {e}", file=sys.stderr)
        sys.exit(1)


# ============================================================================
# Execution Block
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description="Extract ESPA funding call data from a PDF strictly into JSON using LLMs.")
    parser.add_argument("--input", required=True, help="Path to the input PDF file (ESPA Call)")
    parser.add_argument("--output", required=True, help="Path to save the extracted JSON output")
    parser.add_argument("--model", default="azure/gpt-4o-mini", help="LiteLLM model string (default: azure/gpt-4o-mini)")
    
    args = parser.parse_args()
    
    # Safely load the .env file if it exists
    load_dotenv()
    
    print(f"Processing PDF: {args.input}", file=sys.stderr)
    pdf_text = extract_and_trim_pdf(args.input)
    print(f"Extracted {len(pdf_text)} characters for LLM context.", file=sys.stderr)
    
    # Process text through the LiteLLM + Instructor pipeline
    structured_output = extract_data_via_llm(pdf_text, args.model)
    
    # Write the Pydantic model directly to the JSON file
    try:
        with open(args.output, "w", encoding="utf-8") as f:
            # model_dump_json handles serialization of inner models / datetimes appropriately
            f.write(structured_output.model_dump_json(indent=2))
        print(f"Success! Data firmly written to {args.output}", file=sys.stderr)
    except Exception as e:
        print(f"Error writing to output file: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
