import re
from typing import Dict, List, Tuple

# Priority order matters when multiple categories match. Fraud must win over payment/refund wording.
CASE_PRIORITY = [
    "phishing_or_social_engineering",
    "wrong_transfer",
    "payment_failed",
    "refund_request",
    "other",
]

# Weighted keyword and regex patterns. Keep them broad because hackathon test cases may vary.
PATTERNS: Dict[str, List[Tuple[str, int]]] = {
    "phishing_or_social_engineering": [
        (r"\botp\b", 4),
        (r"\bone[ -]?time password\b", 4),
        (r"\bpin\b", 4),
        (r"\bpassword\b", 4),
        (r"\bpasscode\b", 3),
        (r"\bverification code\b", 4),
        (r"\bsecurity code\b", 3),
        (r"\bcvv\b", 4),
        (r"\bcard number\b", 4),
        (r"\bfull card\b", 4),
        (r"\baccount detail", 2),
        (r"\bsomeone (called|call|texted|messaged|asked)", 2),
        (r"\basking (for|my|me)", 2),
        (r"\basked (for|my|me)", 2),
        (r"\bshare (my|your|otp|pin|password|code)", 3),
        (r"\bsuspicious\b", 2),
        (r"\bscam\b|\bfraud\b|\bphishing\b", 3),
        (r"ওটিপি|ও টি পি|otp", 4),
        (r"পিন|pin", 4),
        (r"পাসওয়ার্ড|পাসওয়ার্ড|password", 4),
        (r"সিভিভি|cvv", 4),
        (r"কার্ড নাম্বার|কার্ড নম্বর|card number", 4),
        (r"কোড", 2),
        (r"কল করেছে|ফোন করেছে|মেসেজ করেছে", 2),
    ],
    "wrong_transfer": [
        (r"\bwrong (number|recipient|person|account|wallet|bkash|bikash|nagad)\b", 4),
        (r"\bsent .* wrong\b", 4),
        (r"\btransfer(?:red)? .* wrong\b", 4),
        (r"\bwrongly sent\b", 4),
        (r"\bmistake(?:nly)? sent\b", 3),
        (r"\bby mistake\b", 2),
        (r"\brecover(y)?\b", 1),
        (r"\bget it back\b", 2),
        (r"ভুল নম্বর|ভুল নাম্বার|ভুল অ্যাকাউন্ট|ভুল একাউন্ট", 4),
        (r"ভুল করে .*পাঠ", 4),
        (r"ফেরত চাই|ফিরিয়ে", 1),
    ],
    "payment_failed": [
        (r"\bpayment failed\b", 4),
        (r"\btransaction failed\b", 4),
        (r"\bfailed transaction\b", 4),
        (r"\bfailed but\b", 3),
        (r"\bbalance (was )?deducted\b", 4),
        (r"\bamount (was )?deducted\b", 4),
        (r"\bmoney (was )?deducted\b", 3),
        (r"\bcharged but\b", 3),
        (r"\bdeducted but\b", 3),
        (r"\bdid not go through\b", 2),
        (r"\bnot successful\b", 2),
        (r"পেমেন্ট ফেইল|পেমেন্ট ফেল|পেমেন্ট ব্যর্থ", 4),
        (r"টাকা কেটে|টাকা কাটা|ব্যালেন্স কেটে|ব্যালেন্স কাটা", 4),
        (r"ট্রানজ্যাকশন ফেইল|লেনদেন ব্যর্থ", 4),
    ],
    "refund_request": [
        (r"\brefund\b", 4),
        (r"\breturn my money\b", 3),
        (r"\bmoney back\b", 3),
        (r"\breverse\b|\breversal\b", 3),
        (r"\bcancel(?:led)?\b", 2),
        (r"\bchanged my mind\b", 3),
        (r"\blast transaction\b", 1),
        (r"রিফান্ড|রিফান্ড চাই", 4),
        (r"টাকা ফেরত|টাকা ফিরিয়ে|ফেরত চাই", 3),
        (r"বাতিল", 2),
    ],
}

MONEY_PATTERN = re.compile(
    r"(?:(?:bdt|tk|taka|৳)\s*)?([0-9০-৯,]+)(?:\s*(?:bdt|tk|taka|টাকা|৳))?",
    re.IGNORECASE,
)

BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def normalize_text(value: str) -> str:
    value = (value or "").translate(BENGALI_DIGITS)
    value = value.lower()
    value = re.sub(r"\s+", " ", value).strip()
    return value


def find_matches(text: str) -> tuple[Dict[str, int], Dict[str, List[str]]]:
    scores: Dict[str, int] = {case: 0 for case in PATTERNS}
    matches: Dict[str, List[str]] = {case: [] for case in PATTERNS}

    for case_type, patterns in PATTERNS.items():
        for pattern, weight in patterns:
            if re.search(pattern, text, flags=re.IGNORECASE):
                scores[case_type] += weight
                matches[case_type].append(pattern)

    return scores, matches


def choose_case_type(scores: Dict[str, int]) -> str:
    # Security credential language is high risk; let it override other categories.
    if scores.get("phishing_or_social_engineering", 0) >= 4:
        return "phishing_or_social_engineering"

    best_case = "other"
    best_score = 0
    for case_type in CASE_PRIORITY:
        score = scores.get(case_type, 0)
        if score > best_score:
            best_case = case_type
            best_score = score

    return best_case if best_score > 0 else "other"


def extract_largest_amount(text: str) -> int | None:
    values: List[int] = []
    for match in MONEY_PATTERN.finditer(text):
        raw = match.group(1).replace(",", "")
        if raw.isdigit():
            values.append(int(raw))
    return max(values) if values else None


def is_contested_refund(text: str) -> bool:
    return bool(
        re.search(
            r"\b(contest|unauthorized|unauthorised|charged twice|double charged|not delivered|merchant|did not receive|never received|wrong amount)\b|অননুমোদিত|দুইবার|পাইনি|পায়নি",
            text,
            flags=re.IGNORECASE,
        )
    )


def confidence_for(case_type: str, scores: Dict[str, int], text: str) -> float:
    score = scores.get(case_type, 0)
    if case_type == "other":
        return 0.62
    base = {
        "phishing_or_social_engineering": 0.86,
        "wrong_transfer": 0.78,
        "payment_failed": 0.80,
        "refund_request": 0.76,
    }.get(case_type, 0.70)
    confidence = base + min(score, 10) * 0.015
    # Very direct sample-like phrases should be high confidence.
    if re.search(r"wrong number|payment failed|balance deducted|otp|refund", text, re.IGNORECASE):
        confidence += 0.04
    return round(min(confidence, 0.98), 2)
