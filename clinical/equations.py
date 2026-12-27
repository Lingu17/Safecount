"""Work out what someone could calculate by combining every exact count given so far.

Each answered count is an equation: the people in these cells add up to this number. The cells
are the smallest groups the answered cohorts split the population into, like the regions of a
Venn diagram. If the equations can be combined to count a group of 1 to 9 people, that group is
exposed.

A cell of 10 or more people can never be part of such a group, so it must cancel out completely.
Large cells are therefore eliminated first. Only the equations left with small cells matter, and
there are few of them.
"""

from collections import Counter

# Arithmetic modulo a large prime keeps every step exact, which floating point would not.
PRIME = 2**61 - 1
SEARCH_LIMIT = 2_000


class Equations:
    """Equations in fully reduced form: each has one leading cell that appears in no other.

    The leading cell is a large one whenever the equation contains a large one.
    """

    def __init__(self, everyone, limit):
        self.limit = limit
        self.cells = [everyone] if everyone else []
        self.sizes = [cell.bit_count() for cell in self.cells]
        self.rows = []
        self.leads = []

    def with_count(self, cohort):
        """Return the equations as they would stand if this cohort's count were published."""
        result = Equations(0, self.limit)
        parents = []
        for index, cell in enumerate(self.cells):
            for part in (cell & cohort, cell & ~cohort):
                if part:
                    result.cells.append(part)
                    parents.append(index)
        result.sizes = [cell.bit_count() for cell in result.cells]
        largest = {}
        for index, parent in enumerate(parents):
            if parent not in largest or result.sizes[index] > result.sizes[largest[parent]]:
                largest[parent] = index
        result.rows = [[row[parent] for parent in parents] for row in self.rows]
        result.leads = [largest[lead] for lead in self.leads]
        result._lead_with_large_cells()
        result._add([1 if cell & cohort else 0 for cell in result.cells])
        return result

    def _best_lead(self, row):
        small = None
        for index, value in enumerate(row):
            if value:
                if self.sizes[index] >= self.limit:
                    return index
                small = index if small is None else small
        return small

    def _lead_with_large_cells(self):
        """A split can leave an equation led by a small cell although it still contains a large one."""
        for position, lead in enumerate(self.leads):
            if self.sizes[lead] < self.limit:
                better = self._best_lead(self.rows[position])
                if self.sizes[better] >= self.limit:
                    row = self.rows.pop(position)
                    self.leads.pop(position)
                    self._insert(row, better, position)

    def _add(self, new):
        for row, lead in zip(self.rows, self.leads):
            if new[lead]:
                new = _subtract(new, row, new[lead])
        lead = self._best_lead(new)
        if lead is not None:
            self._insert(new, lead, len(self.rows))

    def _insert(self, new, lead, position):
        inverse = pow(new[lead], -1, PRIME)
        new = [value * inverse % PRIME for value in new]
        self.rows = [_subtract(row, new, row[lead]) if row[lead] else row for row in self.rows]
        self.rows.insert(position, new)
        self.leads.insert(position, lead)

    def expose_a_small_group(self):
        """Return True when the equations can be combined to read: these few people number exactly this many.

        Such an equation has only zeros and ones, and each leading cell appears in one row, so it is a
        plain sum of rows. If the sums run past SEARCH_LIMIT, the answer is True, because a count that
        cannot be proved safe is not published exactly.
        """
        rows = self._rows_that_could_combine()
        touching = {}
        for index, (row, _) in enumerate(rows):
            for cell in row:
                touching[cell] = touching.get(cell, 0) | 1 << index
        # Each entry is a sum so far, the people it cannot lose, and the rows it may still add.
        waiting = [(row, size, ~0 << index + 1) for index, (row, size) in enumerate(rows)]
        for _ in range(SEARCH_LIMIT):
            if not waiting:
                return False
            total, people, allowed = waiting.pop()
            wrong = [cell for cell, value in total.items() if value != 1]
            if not wrong and sum(self.sizes[cell] for cell in total) < self.limit:
                return True
            for index in _next_rows(wrong, total, touching, allowed):
                allowed &= ~(1 << index)
                row, size = rows[index]
                if people + size < self.limit:
                    waiting.append((_sum(total, row), people + size, allowed))
        return bool(waiting)

    def _rows_that_could_combine(self):
        """Return [(row without its zeros, people it always adds)], leaving out rows no small group can use.

        A cell that only one row touches keeps its value in every sum, so it must be a one, and its
        people always count.
        """
        rows = [{cell: value for cell, value in enumerate(row) if value}
                for row, lead in zip(self.rows, self.leads) if self.sizes[lead] < self.limit]
        while True:
            uses = Counter(cell for row in rows for cell in row)
            kept = []
            for row in rows:
                own = [cell for cell in row if uses[cell] == 1]
                people = sum(self.sizes[cell] for cell in own)
                if people < self.limit and all(row[cell] == 1 for cell in own):
                    kept.append((row, people))
            if len(kept) == len(rows):
                return kept
            rows = [row for row, _ in kept]


def _next_rows(wrong, total, touching, allowed):
    """Return the rows worth adding. A wrong value must be cancelled, so only rows that touch it can help."""
    if wrong:
        choices = min((touching[cell] & allowed for cell in wrong), key=int.bit_count)
    else:
        choices = 0
        for cell in total:
            choices |= touching[cell] & allowed
    return [index for index in range(choices.bit_length()) if choices >> index & 1]


def _sum(first, second):
    total = dict(first)
    for cell, value in second.items():
        value = (total.pop(cell, 0) + value) % PRIME
        if value:
            total[cell] = value
    return total


def _subtract(row, other, times):
    return [(a - times * b) % PRIME if b else a for a, b in zip(row, other)]
