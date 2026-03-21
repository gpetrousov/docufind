# Valid region codes for regionCodes and regionCodeEntities fields
VALID_REGIONS = [
    "ΑΝΑΤΟΛΙΚΗ ΑΤΤΙΚΗ",
    "ΑΝΑΤΟΛΙΚΗ ΜΑΚΕΔΟΝΙΑ, ΘΡΑΚΗ",
    "ΒΟΡΕΙΟ ΑΙΓΑΙΟ",
    "ΒΟΡΕΙΟΣ ΤΟΜΕΑΣ ΑΘΗΝΩΝ",
    "ΔΥΤΙΚΗ ΑΤΤΙΚΗ",
    "ΔΥΤΙΚΗ ΕΛΛΑΔΑ",
    "ΔΥΤΙΚΗ ΜΑΚΕΔΟΝΙΑ",
    "ΔΥΤΙΚΟΣ ΤΟΜΕΑΣ ΑΘΗΝΩΝ",
    "ΗΠΕΙΡΟΣ",
    "ΘΕΣΣΑΛΙΑ",
    "ΙΟΝΙΑ ΝΗΣΙΑ",
    "ΚΕΝΤΡΙΚΗ ΜΑΚΕΔΟΝΙΑ",
    "ΚΕΝΤΡΙΚΟΣ ΤΟΜΕΑΣ ΑΘΗΝΩΝ",
    "ΚΡΗΤΗ",
    "ΝΟΤΙΟ ΑΙΓΑΙΟ",
    "ΝΟΤΙΟΣ ΤΟΜΕΑΣ ΑΘΗΝΩΝ",
    "ΠΕΙΡΑΙΑΣ, ΝΗΣΟΙ",
    "ΠΕΛΟΠΟΝΝΗΣΟΣ",
    "ΣΤΕΡΕΑ ΕΛΛΑΔΑ",
    "ΑΘΗΝΑ",
    "ΝΗΣΟΙ ΑΙΓΑΙΟΥ",
    "ΜΑΚΕΔΟΝΙΑ",
    "ΑΤΤΙΚΗ"
]

# OpenAPI 3 schema dictionary for Gemini native Structured Outputs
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
                "type": "string",
                "enum": VALID_REGIONS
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
                            "type": "string",
                            "enum": VALID_REGIONS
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
                            "type": "string",
                            "enum": VALID_REGIONS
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
