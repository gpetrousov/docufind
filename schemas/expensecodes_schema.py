EXPENSECODES_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "callCode": {
            "type": "string",
            "description": "The funding call identifier/code, to link this result back to the main extraction."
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
        }
    },
    "required": [
        "callCode",
        "expenses"
    ]
}
