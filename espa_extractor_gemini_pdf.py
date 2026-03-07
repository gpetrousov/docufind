import argparse
import os
import time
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
                temperature=0.0  # Lowest temperature for deterministic data extraction
            ),
        )
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(response.text)
            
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
