from delivery.models import Customer

CANDIDATE = 'candidate'
RECRUITER = 'recruiter'


def resolve_ai_role(user):
    """Return (assistant role, Customer) for a signed-in user, or (None, customer).

    Mirrors the project's existing rules: staff and approved recruiters get the
    recruiter assistant, candidates get the career assistant, and pending
    recruiters get nothing.
    """
    if not user.is_authenticated:
        return None, None
    customer = Customer.objects.filter(user=user).first()
    if user.is_staff:
        return RECRUITER, customer
    if customer is not None and customer.role == Customer.CANDIDATE:
        return CANDIDATE, customer
    if customer is not None and customer.role == Customer.RECRUITER:
        return RECRUITER, customer
    return None, customer
