from django import template

register = template.Library()


@register.inclusion_tag("courses/part_buttons.html", takes_context=True)
def part_buttons(context, kind, part):
    return {"kind": kind, "part": part, "actions": [("up", "↑"), ("down", "↓"), ("delete", "Delete")], "csrf_token": context["csrf_token"]}
