from django import template

register = template.Library()


@register.filter
def display_name(user):
    if user is None:
        return "Unassigned"
    return user.get_full_name() or user.username


@register.filter
def initials(user):
    if user is None:
        return "?"
    parts = [p for p in (user.first_name, user.last_name) if p]
    if parts:
        return "".join(p[0] for p in parts).upper()[:2]
    return user.username[:2].upper()
