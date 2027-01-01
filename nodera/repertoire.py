"""Use the published solver first, then try fresh rules inferred from whole demonstrations."""

from . import expansion_rules, induction, reduction_rules, scene_rules, synthesis


def compare(demos, query):
    """Return ordered old and new candidate lists. Each generator sees only examples and a query."""
    original = synthesis.proposals(demos, query)
    if original:
        return original, original
    examples = [([list(row) for row in g], [list(row) for row in target]) for g, target in demos]
    query = [list(row) for row in query]
    unique = {}
    for module in (scene_rules, expansion_rules, reduction_rules):
        for item in module.proposals(examples, query):
            output = induction._grid(item["output"])
            unique.setdefault(output, dict(rule=item["rule"], output=list(map(list, output))))
            if len(unique) == 3:
                return [], list(unique.values())
    return [], list(unique.values())


def proposals(demos, query):
    return compare(demos, query)[1]
