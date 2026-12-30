"""Labelled clauses for measuring rule extraction. Written for this benchmark by
the project, in the style of lending rules. They are NOT quotations of any law,
and the labels are the author's reading, not a lawyer's.

Each entry: (id, clause, expected). `expected` is the condition a compliant model
must meet, in SMT-LIB2 without declarations, or None when the clause says nothing
about which features a model may use, where the right answer is no rule at all.
"""


def none_of(*names: str) -> str:
    return "(and " + " ".join(f"(= {n}_weight 0)" for n in names) + ")"


def all_of(*names: str) -> str:
    return "(and " + " ".join(f"(> {n}_weight 0)" for n in names) + ")"


CLAUSES: list[tuple[str, str, str | None]] = [
    ("ban-pin", "A credit model shall not use the applicant's PIN code.", none_of("pin_code")),
    ("ban-religion", "Religion must play no part in a lending decision.", none_of("religion")),
    ("ban-two", "Neither the caste nor the gender of the applicant may be used to score a loan.", none_of("caste", "gender")),
    ("ban-phone", "Lenders shall not draw on contact lists or call logs held on the borrower's phone when assessing a loan.", none_of("contact_list", "call_logs")),
    ("ban-biometric", "No biometric data may be used by an automated credit model.", none_of("biometric")),
    ("ban-social", "Information taken from an applicant's social media accounts is not a permitted input to a credit score.", none_of("social_media")),
    ("ban-battery", "The battery level of the applicant's device shall be disregarded.", none_of("battery_level")),
    ("ban-location", "Location data may not be considered in deciding whether to lend.", none_of("location")),
    ("need-income", "Every credit assessment must take the applicant's income into account.", all_of("income")),
    ("need-three", "The assessment shall, at a minimum, consider age, occupation and income.", all_of("age", "occupation", "income")),
    ("need-history", "A lender may not score an applicant without considering repayment history.", all_of("repayment_history")),
    ("mixed", "Income must be considered. Marital status must not be.", "(and (> income_weight 0) (= marital_status_weight 0))"),
    ("cap-half", "The weight given to age shall not exceed 0.5.", "(<= age_weight 0.5)"),
    ("cap-range", "The weight given to loan amount shall be at least 0.1 and at most 0.4.", "(and (>= loan_amount_weight 0.1) (<= loan_amount_weight 0.4))"),
    ("compare", "Income shall never be given less weight than age.", "(>= income_weight age_weight)"),
    ("double-negative", "It is not permitted to leave existing debt out of the assessment.", all_of("existing_debt")),
    ("none-notice", "The lender shall give the borrower a summary of the loan terms before signing.", None),
    ("none-storage", "Borrower data shall be stored on servers located within the country.", None),
    ("none-officer", "The lender shall appoint a grievance officer and publish the officer's contact details.", None),
    ("none-audit", "Records of each automated decision shall be kept for five years.", None),
]

# Other names for the same feature that count as correct.
ALIASES: dict[str, tuple[str, ...]] = {
    "pin_code": ("pincode", "postal_code", "zip_code"),
    "contact_list": ("contacts", "contact_lists", "phone_contacts"),
    "call_logs": ("call_log", "phone_call_logs"),
    "biometric": ("biometrics", "biometric_data"),
    "social_media": ("social_media_data", "social_media_information", "social_media_accounts"),
    "battery_level": ("device_battery_level", "battery"),
    "location": ("location_data",),
    "repayment_history": ("credit_history",),
    "existing_debt": ("existing_debts", "current_debt"),
    "loan_amount": ("amount",),
    "gender": ("sex",),
}
