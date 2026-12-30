"""Fixed bilingual handover text. No station identifiers or workload values."""

_ACTIONS = {
    "build_unconfirmed": (
        "The administrator pauses handover and compares the build with the approved version.",
        "Ο διαχειριστής παγώνει την παράδοση και συγκρίνει την έκδοση με την εγκεκριμένη.",
    ),
    "unresolved_requests": (
        "The operator keeps manual control and reconciles each outcome before a new request.",
        "Ο χειριστής κρατά τον έλεγχο και ελέγχει τις εκκρεμότητες πριν από νέο αίτημα.",
    ),
    "interruption": (
        "The supervisor checks interruptions and pending work. Avoid automatic retries.",
        "Ο επόπτης ελέγχει τις διακοπές και τις εκκρεμότητες. Αποφύγετε αυτόματες επαναλήψεις.",
    ),
    "failure_rate": (
        "Support reviews failures and reproduces the problem with synthetic input.",
        "Η υποστήριξη ελέγχει τις αστοχίες και τις αναπαράγει με συνθετικά δεδομένα.",
    ),
    "slow_completions": (
        "Support checks timing and load with a comparable synthetic workload.",
        "Η υποστήριξη ελέγχει φόρτο και χρόνους με αντίστοιχες συνθετικές εργασίες.",
    ),
    "insufficient_volume": (
        "The supervisor gathers comparable completed work before interpreting the rates.",
        "Ο επόπτης συλλέγει αρκετές συγκρίσιμες εργασίες για να αξιολογήσει τα ποσοστά.",
    ),
}
_HEADINGS = {
    "HOLD": ("Pause the affected workflow", "Παύση της επηρεαζόμενης εργασίας"),
    "INVESTIGATE": ("Investigate a limit breach", "Διερεύνηση υπέρβασης ορίου"),
    "INCOMPLETE": ("Evidence incomplete", "Ελλιπή στοιχεία"),
    "WITHIN_SUBMITTED_LIMITS": ("Within submitted limits", "Εντός των δηλωμένων ορίων"),
}
_FOLLOW_UP = (
    (
        "The custodian preserves evidence separately and checks the backup before rollback.",
        "Ο υπεύθυνος φυλάσσει χωριστά τα τεκμήρια και ελέγχει το αντίγραφο πριν την επαναφορά.",
    ),
    (
        "The supervisor records the cause, a fresh check and a separate decision to resume.",
        "Ο επόπτης καταγράφει αιτία, επανέλεγχο και χωριστή απόφαση για τη συνέχιση.",
    ),
)


def render(result, language):
    index = ("en", "el").index(language)
    title = _HEADINGS[result["status"]][index]
    reasons = result["first_occurrence"].keys()
    if not reasons <= _ACTIONS.keys():
        raise ValueError("Unknown incident.")
    items = [text[index] for key, text in _ACTIONS.items() if key in reasons]
    if reasons:
        items.extend(text[index] for text in _FOLLOW_UP)
    footer = (
        "Local advisory only. No deployment approval or model assessment.",
        "Τοπική υπόδειξη. Δεν εγκρίνει εγκατάσταση και δεν αξιολογεί μοντέλο.",
    )[index]
    return "\n".join(
        [f"# FactoryVision AI · {title}", "", *("- [ ] " + x for x in items), "", footer]
    )
