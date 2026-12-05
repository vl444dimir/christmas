from collections import deque
from random import SystemRandom


def match_recipients(members, exclusions):
    """Find a complete matching, with a fresh random order for each draw."""
    blocked = {frozenset(pair) for pair in exclusions}
    random = SystemRandom()
    options = {}
    for giver in members:
        allowed = [person for person in members if person != giver and frozenset((giver, person)) not in blocked]
        random.shuffle(allowed)
        options[giver] = allowed

    # An occupied recipient can move to another giver along an alternating path.
    owners = {}
    matches = {}
    for start in sorted(members, key=lambda person: len(options[person])):
        queue = deque([start])
        reached_by = {}
        free = None
        while queue and free is None:
            giver = queue.popleft()
            for recipient in options[giver]:
                if recipient in reached_by:
                    continue
                reached_by[recipient] = giver
                if recipient not in owners:
                    free = recipient
                    break
                queue.append(owners[recipient])
        if free is None:
            raise ValueError("Невозможно распределить подарки. Измените исключения или пригласите ещё участника.")
        while free is not None:
            giver = reached_by[free]
            previous = matches.get(giver)
            matches[giver] = free
            owners[free] = giver
            free = previous
    return matches
