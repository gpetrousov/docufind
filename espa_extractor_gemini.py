# requirements.txt
# PyMuPDF==1.25.1
# google-genai==0.3.0
# python-dotenv==1.0.1

import argparse
import os
import fitz  # PyMuPDF
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Define JSON schema for the Gemini native Structured Outputs
# Using standard OpenAPI 3 schema dictionary format
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "code": {
            "type": "string"
        },
        "title": {
            "type": "string"
        },
        "description": {
            "type": "string"
        },
        "fundingSourceCode": {
            "type": "string"
        },
        "subsidyTypeCodes": {
            "type": "array",
            "items": {
                "type": "string"
            }
        },
        "startOfSubmission": {
            "type": "string",
            "format": "date"
        },
        "startOfSubmissionText": {
            "type": "string"
        },
        "endOfSubmission": {
            "type": "string",
            "format": "date"
        },
        "endOfSubmissionText": {
            "type": "string"
        },
        "maxRequestPerAFM": {
            "type": "integer"
        },
        "minFundingAmount": {
            "type": "number"
        },
        "maxFundingAmount": {
            "type": "number"
        },
        "companySizeCodes": {
            "type": "array",
            "items": {
                "type": "string"
            }
        },
        "legalFormCodes": {
            "type": "array",
            "items": {
                "type": "string"
            }
        },
        "companyTypeCodes": {
            "type": "array",
            "items": {
                "type": "string"
            }
        },
        "regionCodes": {
            "type": "array",
            "items": {
                "type": "string"
            }
        },
        "kadCodes": {
            "type": "array",
            "items": {
                "type": "string"
            }
        },
        "investmentAmounts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "companySizes": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    },
                    "regionCodeEntities": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    },
                    "minInvestmentAmount": {
                        "type": "number",
                        "nullable": True
                    },
                    "maxInvestmentAmount": {
                        "type": "number",
                        "nullable": True
                    }
                },
                "required": [
                    "companySizes",
                    "regionCodeEntities",
                    "minInvestmentAmount",
                    "maxInvestmentAmount"
                ]
            }
        },
        "supportRates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "companySizes": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    },
                    "laws": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "lawCode": {
                                    "type": "string"
                                }
                            },
                            "required": [
                                "lawCode"
                            ]
                        }
                    },
                    "regionCodeEntities": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    },
                    "percentage": {
                        "type": "number"
                    },
                    "expenseIds": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    }
                },
                "required": [
                    "companySizes",
                    "laws",
                    "regionCodeEntities",
                    "percentage",
                    "expenseIds"
                ]
            }
        },
        "expenses": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "expenseId": {
                        "type": "string"
                    },
                    "category": {
                        "type": "string"
                    },
                    "subcategory": {
                        "type": "string"
                    },
                    "description": {
                        "type": "string",
                        "nullable": True
                    },
                    "maxAmount": {
                        "type": "number",
                        "nullable": True
                    },
                    "expenseClassCode": {
                        "type": "string"
                    }
                },
                "required": [
                    "expenseId",
                    "category",
                    "subcategory",
                    "description",
                    "maxAmount",
                    "expenseClassCode"
                ]
            }
        },
        "laws": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "lawCode": {
                        "type": "string"
                    }
                },
                "required": [
                    "lawCode"
                ]
            }
        }
    },
    "required": [
        "code",
        "title",
        "description",
        "fundingSourceCode",
        "subsidyTypeCodes",
        "startOfSubmission",
        "startOfSubmissionText",
        "endOfSubmission",
        "endOfSubmissionText",
        "maxRequestPerAFM",
        "minFundingAmount",
        "maxFundingAmount",
        "companySizeCodes",
        "legalFormCodes",
        "companyTypeCodes",
        "regionCodes",
        "kadCodes",
        "investmentAmounts",
        "supportRates",
        "expenses",
        "laws"
    ]
}

def extract_pdf_text_with_trimming(pdf_path: str) -> str:
    """
    Extract text from a PDF and trim the preamble (legal background) 
    using heuristics common in Greek ESPA bureaucratic calls.
    """
    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        raise RuntimeError(f"Failed to open PDF {pdf_path}: {e}")

    full_text = ""
    for page in doc:
        # Extract text; PyMuPDF handles UTF-8 by default
        full_text += page.get_text()
        
    keyword_variants = [
        "Αποφασίζουμε", "ΑΠΟΦΑΣΙΖΟΥΜΕ", 
        "Προκηρύσσουμε", "ΠΡΟΚΗΡΥΣΣΟΥΜΕ",
        "ΚΑΛΕΙ", "καλεί", "Καλούμε", "ΚΑΛΟΥΜΕ"
    ]
    
    trim_index = -1
    for keyword in keyword_variants:
        index = full_text.find(keyword)
        if index != -1:
            # We want the earliest occurrence of any of the keywords
            if trim_index == -1 or index < trim_index:
                trim_index = index
                
    if trim_index != -1:
        return full_text[trim_index:]
        
    return full_text

def analyze_espa_call(text: str, output_path: str):
    """
    Sends text to Gemini to extract structured JSON based on RESPONSE_SCHEMA.
    """
    # Uses the GEMINI_API_KEY from environment variables by default
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    
    system_instruction = (
        "You are an expert grant writer and data analyst specializing in Greek funding proposals "
        "and programs (like ESPA). Your task is to extract exact data fields from the provided "
        "Greek bureaucratic document text according to the required schema.\n\n"
        "Instructions:\n"
        "- Extract all required fields accurately based strictly on the provided text.\n"
        "- If a field is genuinely not mentioned or cannot be inferred with certainty, return null "
        "or an empty value (e.g., empty string or empty array) based on the schema type.\n"
        "- Do not invent, hallucinate, or assume information.\n"
        "- Dates should be formatted as expected (e.g., YYYY-MM-DD) if identifiable.\n"
        "- The output must follow the strictly enforced JSON schema provided."
    )
    
    print("Initiating Gemini API call...")
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=text,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=RESPONSE_SCHEMA,
                system_instruction=system_instruction,
                temperature=0.0  # Lowest temperature for deterministic data extraction
            ),
        )
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(response.text)
            
        print(f"Extraction successful! JSON data written to {output_path}")
        
    except Exception as e:
        print(f"Error during Gemini generation: {e}")

def main():
    parser = argparse.ArgumentParser(description="Extract structured JSON data from ESPA funding call PDFs using Gemini.")
    parser.add_argument("--input", required=True, help="Path to the input PDF file")
    parser.add_argument("--output", required=True, help="Path to save the extracted JSON file")
    args = parser.parse_args()
    
    load_dotenv()
    
    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY environment variable is not set. Please set it in a .env file.")
        return
        
    print(f"Processing PDF file: {args.input}")
    try:
        trimmed_text = extract_pdf_text_with_trimming(args.input)
    except Exception as e:
        print(f"PDF extraction error: {e}")
        return
        
    print(f"Text extracted and trimmed. Total text length: {len(trimmed_text)} characters.")
    
    analyze_espa_call(trimmed_text, args.output)

if __name__ == "__main__":
    main()
