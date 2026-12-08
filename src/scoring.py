"""Calculate the Allergen Information Score (AIS)."""


def calculate_score(result: dict) -> int | None:
    """Return the highest applicable score, or None if unknown."""

    if result.get("extraction_status") != "completed":
        return None

    # Score 4: Explicit allergen information
    if (
        result.get("allergen_disclosure", 0) > 0
        or result.get("allergen_labels", 0) > 0
    ):
        return 4

    # Score 3: Named allergens and related ingredients
    if result.get("named_allergens", 0) > 0:
        return 3

    # Score 2: General dietary labels
    if result.get("dietary_labels", 0) > 0:
        return 2

    # Score 1: Allergy awareness
    if (
        result.get("allergy_instructions", 0) > 0
        or result.get("cross_contact", 0) > 0
    ):
        return 1

    # Score 0: Menu candidates retrieved, but no signals detected
    if result.get("menu_discovery_status") == "menu_candidates_retrieved":
        return 0

    # Insufficient information to assign a score
    return None