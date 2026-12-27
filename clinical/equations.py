"""Work out what someone could calculate by combining every exact count given so far.

Each answered count is an equation: the people in these cells add up to this number. The cells
are the smallest groups the answered cohorts split the population into, like the regions of a
Venn diagram. If the equations can be solved for a group of 1 to 9 people, that group is exposed.
"""

# Arithmetic modulo a large prime keeps every step exact, which floating point would not.
PRIME = 2**61 - 1


class Equations:
    """Equations in fully reduced form: each has one leading cell that appears in no other."""

    def __init__(self, everyone):
        self.cells = [everyone] if everyone else []
        self.rows = []
        self.leads = []

    def with_count(self, cohort):
        """Return the equations as they would stand if this cohort's count were published."""
        result = Equations(0)
        parents = []
        for index, cell in enumerate(self.cells):
            for part in (cell & cohort, cell & ~cohort):
                if part:
                    result.cells.append(part)
                    parents.append(index)
        result.rows = [[row[parent] for parent in parents] for row in self.rows]
        result.leads = [parents.index(lead) for lead in self.leads]
        result._add([1 if cell & cohort else 0 for cell in result.cells])
        return result

    def _add(self, new):
        for row, lead in zip(self.rows, self.leads):
            if new[lead]:
                new = _subtract(new, row, new[lead])
        lead = next((index for index, value in enumerate(new) if value), None)
        if lead is None:
            return
        inverse = pow(new[lead], -1, PRIME)
        new = [value * inverse % PRIME for value in new]
        self.rows = [_subtract(row, new, row[lead]) if row[lead] else row for row in self.rows]
        self.rows.append(new)
        self.leads.append(lead)

    def expose_group_under(self, limit):
        """Return True when some equation reads: these few people number exactly this many."""
        for row in self.rows:
            members = 0
            for value, cell in zip(row, self.cells):
                if value > 1:
                    break
                if value:
                    members += cell.bit_count()
                    if members >= limit:
                        break
            else:
                return True
        return False


def _subtract(row, other, times):
    return [(a - times * b) % PRIME if b else a for a, b in zip(row, other)]
