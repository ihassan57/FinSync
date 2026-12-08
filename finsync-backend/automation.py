import re
from datetime import datetime

def parse_bank_sms(sms_text: str):
    """
    Parses unstructured transaction SMS messages from Pakistani banks/wallets (Meezan, UBL, HBL, JazzCash).
    Extracts amount, merchant, and transaction type (debit/credit).
    """
    text = sms_text.lower()
    
    # Extract Amount (matches Rs. 1,500 or PKR 500 or just numbers with currency keywords)
    amount_match = re.search(r'(?:rs\.?|pkr)\s*([\d,]+\.?\d*)', text)
    if not amount_match:
        # Fallback numeric pattern search
        amount_match = re.search(r'([\d,]+\.\d{2})', text)
    
    amount = float(amount_match.group(1).replace(',', '')) if amount_match else 0.0
    
    # Determine type (Debit vs Credit)
    is_credit = any(keyword in text for keyword in ['credited', 'received', 'deposited', 'inflow'])
    tx_type = "Income" if is_credit else "Expense"
    
    # Extract Merchant / Source description (e.g., "at FOODPANDA", "to UBL", "POS-Karachi")
    merchant = "Unknown Merchant"
    at_match = re.search(r'(?:at|to|from|via)\s+([a-zA-Z0-9\s\*]+?)(?:\s+on|\s+avl|\s+bal|\.|$)', sms_text, re.IGNORECASE)
    if at_match:
        merchant = at_match.group(1).strip()
    
    return {
        "amount": amount,
        "type": tx_type,
        "merchant": merchant,
        "date": datetime.utcnow()
    }

def ai_categorize_transaction(merchant_text: str, description: str = ""):
    """
    Rule-based AI categorization engine mapping transaction text to category names.
    """
    combined = (merchant_text + " " + description).lower()
    
    if any(k in combined for k in ['foodpump', 'foodpanda', 'mcdonalds', 'kfc', 'restaurant', 'cafe', 'tea', 'biryani', 'mess', 'kiryana', 'grocery', 'supermarket']):
        return "Food"
    elif any(k in combined for k in ['uber', 'careem', 'indrive', 'petrol', 'fuel', 'shell', 'PSO', 'rickshaw', 'metro', 'transport']):
        return "Transport"
    elif any(k in combined for k in ['lesco', 'ssgc', 'ptcl', 'utility', 'electricity', 'bill', 'wifi', 'broadband']):
        return "Utilities"
    elif any(k in combined for k in ['netflix', 'spotify', 'cinema', 'movie', 'game', 'entertainment']):
        return "Entertainment"
    elif any(k in combined for k in ['salary', 'stipend', 'transfer from', 'credit of rs']):
        return "Salary"
    elif any(k in combined for k in ['daraz', 'shopping', 'mall', 'clothes', 'zara']):
        return "Shopping"
    
    return "Food" # Default fallback category