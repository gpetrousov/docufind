# Dedicated schema for the KadCodes extractor (separate from the main ESPA extractor)

KADCODES_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "callCode": {
            "type": "string",
            "description": "The funding call identifier/code, to link this result back to the main extraction."
        },
        "kadCodes": {
            "type": "array",
            "items": {
                "type": "string"
            },
            "description": "Complete list of eligible KAD codes exactly as they appear in the document."
        },
        "excludedKadCodes": {
            "type": "array",
            "items": {
                "type": "string"
            },
            "description": "KAD codes explicitly listed as NOT eligible / excluded."
        },
        "kadCodeNotes": {
            "type": "string",
            "nullable": True,
            "description": "Any notes about ambiguity, ranges, or uncertainty in the KAD code extraction."
        }
    },
    "required": [
        "callCode",
        "kadCodes",
        "excludedKadCodes",
        "kadCodeNotes"
    ]
}
