"""Meridian Regional's internal routing taxonomy.

Deliberately NOT the CFPB taxonomy. A real customer has their own org chart,
and mapping the public taxonomy onto it is the integration work. The CFPB
label is a hint, never ground truth -- see docs/02-data-profile.md.
"""

# --- Owning teams (Meridian's actual org) -------------------------------

TEAMS = {
    "CREDIT_REPORTING": "Credit Bureau Disputes",
    "COLLECTIONS": "Collections Oversight",
    "CARDS": "Card Services",
    "DEPOSITS": "Deposit Operations",
    "MORTGAGE": "Mortgage Servicing",
    "LENDING": "Consumer Lending",
    "PAYMENTS": "Payments & Transfers",
    "UNROUTABLE": "Manual Review Queue",
}

# CFPB product string -> Meridian team. Several CFPB categories collapse into
# one Meridian team, which is where misroutes get expensive.
CFPB_TO_TEAM = {
    "Credit reporting, credit repair services, or other personal consumer reports": "CREDIT_REPORTING",
    "Credit reporting or other personal consumer reports": "CREDIT_REPORTING",
    "Debt collection": "COLLECTIONS",
    "Credit card or prepaid card": "CARDS",
    "Credit card": "CARDS",
    "Prepaid card": "CARDS",
    "Checking or savings account": "DEPOSITS",
    "Bank account or service": "DEPOSITS",
    "Mortgage": "MORTGAGE",
    "Vehicle loan or lease": "LENDING",
    "Student loan": "LENDING",
    "Payday loan, title loan, or personal loan": "LENDING",
    "Payday loan, title loan, personal loan, or advance loan": "LENDING",
    "Consumer Loan": "LENDING",
    "Money transfer, virtual currency, or money service": "PAYMENTS",
    "Money transfers": "PAYMENTS",
}

# --- Urgency tiers ------------------------------------------------------
#
# Tier definitions are written from Dana's risk posture, not from severity
# of consumer harm. That distinction matters: a devastating problem with no
# legal or regulatory exposure is still tier 2 for routing purposes, and
# saying so plainly is more honest than pretending the bank optimizes for
# consumer distress.

URGENCY = {
    3: (
        "LEGAL_OR_REGULATORY -- consumer names an attorney, lawsuit, "
        "litigation, regulator, or formal complaint to a government body. "
        "48-hour clock. Never auto-close."
    ),
    2: (
        "ELEVATED -- alleges fraud, identity theft, unauthorized access, "
        "discrimination, or ongoing financial harm (foreclosure, "
        "repossession, account frozen, wages garnished)."
    ),
    1: (
        "STANDARD -- service failure, fee dispute, reporting error, "
        "poor communication. The default."
    ),
}

VALID_TEAMS = set(TEAMS)
VALID_URGENCY = set(URGENCY)


def cfpb_hint(product: str | None) -> str:
    """Map a CFPB product string to a Meridian team, or UNROUTABLE."""
    if not product:
        return "UNROUTABLE"
    return CFPB_TO_TEAM.get(product.strip(), "UNROUTABLE")
