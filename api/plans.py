from fastapi import APIRouter

router = APIRouter()

_PLANS = [
    {
        "id": "free",
        "name": "Free",
        "price": 0,
        "currency": "USD",
        "billingPeriod": "forever",
        "scansPerMonth": 20,
        "features": [
            "Audio + video AI detection",
            "Up to 125 MB per file",
            "Basic plain-English explanations",
        ],
        "priorityQueue": False,
        "apiAccess": False,
    },
    {
        "id": "pro",
        "name": "Pro",
        "price": 8.99,
        "currency": "USD",
        "billingPeriod": "month",
        "scansPerMonth": 500,
        "features": [
            "Full, unblurred evidence charts",
            "Dispute incorrect results",
        ],
        "priorityQueue": False,
        "apiAccess": False,
        "trialDays": 7,
    },
    {
        "id": "team",
        "name": "Team",
        "price": 24,
        "currency": "USD",
        "billingPeriod": "month",
        "scansPerMonth": None,
        "seats": 5,
        "features": [
            "5 seats included",
            "API access · 10k calls/mo",
            "SSO + audit log",
            "Dedicated model tuning",
            "Priority support",
        ],
        "priorityQueue": True,
        "apiAccess": True,
        "apiCallsPerMonth": 10000,
    },
    {
        "id": "enterprise",
        "name": "Enterprise",
        "price": 500,
        "currency": "USD",
        "billingPeriod": "month",
        "scansPerMonth": None,
        "seats": 25,
        "features": [
            "25 seats included",
            "Full web app access",
            "API access · 100k calls/mo",
            "SSO + SCIM provisioning",
            "Dedicated account manager",
            "Custom model fine-tuning",
            "SLA-backed priority support",
        ],
        "priorityQueue": True,
        "apiAccess": True,
        "apiCallsPerMonth": 100000,
    },
]


@router.get("")
def list_plans():
    return {"plans": _PLANS}
