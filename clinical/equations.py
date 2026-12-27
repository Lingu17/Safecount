"""Work out what someone could calculate by combining every exact count given so far.

Each answered count is an equation: the people in these cells add up to this number. The cells
are the smallest groups the answered cohorts split the population into, like the regions of a
Venn diagram. If the equations can be combined to count a group of 1 to 9 people, that group is
exposed.

A cell of 10 or more people can never be part of such a group, so it must cancel out completely.
Large cells are therefore eliminated first. Small cells that always appear together are then
treated as one, which often makes another large cell. Few equations are left to search.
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
        rows, sizes = self._rows_that_could_combine()
        touching = {}
        for index, row in enumerate(rows):
            for cell in row:
                touching[cell] = touching.get(cell, 0) | 1 << index
        # Each entry is a sum so far and the rows it may still add.
        waiting = [(row, ~0 << index + 1) for index, row in enumerate(rows)]
        for _ in range(SEARCH_LIMIT):
            if not waiting:
                return False
            total, allowed = waiting.pop()
            # People that no remaining row touches stay in the sum, so ten of them end this path.
            if sum(sizes[cell] for cell in total if not touching[cell] & allowed) >= self.limit:
                continue
            wrong = [cell for cell, value in total.items() if value != 1]
            if not wrong and sum(sizes[cell] for cell in total) < self.limit:
                return True
            for index in _next_rows(wrong, total, touching, allowed):
                allowed &= ~(1 << index)
                waiting.append((_add(dict(total), rows[index], 1), allowed))
        return bool(waiting)

    def _rows_that_could_combine(self):
        """Return (rows without their zeros, cell sizes), leaving out rows no small group can use.

        Cells with the same value in every row always end up with the same total, so they count as one
        cell. When that makes a cell of 10 or more people, it must cancel out like any large cell. So
        must a cell that only one row touches with a value other than one. Removing them makes more
        cells alike, so this repeats until nothing changes.
        """
        rows = [{cell: value for cell, value in enumerate(row) if value}
                for row, lead in zip(self.rows, self.leads) if self.sizes[lead] < self.limit]
        sizes = self.sizes
        while True:
            rows, sizes, columns = _merge_equal_cells(rows, sizes)
            must_cancel = [
                cell for cell, column in enumerate(columns)
                if sizes[cell] >= self.limit or len(column) == 1 and column[0][1] != 1
            ]
            if not must_cancel:
                return rows, sizes
            for cell in sorted(must_cancel, key=lambda cell: len(columns[cell])):
                _cancel(rows, cell)


def _merge_equal_cells(rows, sizes):
    """Return (rows, sizes, columns) with one cell for each distinct column of [(row, value), ...]."""
    columns = {}
    for index, row in enumerate(rows):
        for cell, value in row.items():
            columns.setdefault(cell, []).append((index, value))
    merged = Counter()
    for cell, column in columns.items():
        merged[tuple(column)] += sizes[cell]
    rows = [{} for _ in rows]
    for cell, column in enumerate(merged):
        for index, value in column:
            rows[index][cell] = value
    return [row for row in rows if row], list(merged.values()), list(merged)


def _cancel(rows, cell):
    """Use the shortest row that has this cell to remove it from the others, then drop that row."""
    using = [row for row in rows if cell in row]
    if not using:
        return
    shortest = min(using, key=len)
    rows[:] = [row for row in rows if row is not shortest]
    inverse = pow(shortest[cell], -1, PRIME)
    for row in using:
        if row is not shortest:
            _add(row, shortest, -row[cell] * inverse)


def _next_rows(wrong, total, touching, allowed):
    """Return the rows worth adding. A wrong value must be cancelled, so only rows that touch it can help."""
    if wrong:
        choices = min((touching[cell] & allowed for cell in wrong), key=int.bit_count)
    else:
        choices = 0
        for cell in total:
            choices |= touching[cell] & allowed
    return [index for index in range(choices.bit_length()) if choices >> index & 1]


def _add(row, other, times):
    """Add a multiple of one row to another, in place, keeping no zeros."""
    for cell, value in other.items():
        value = (row.get(cell, 0) + times * value) % PRIME
        if value:
            row[cell] = value
        else:
            row.pop(cell, None)
    return row


def _subtract(row, other, times):
    return [(a - times * b) % PRIME if b else a for a, b in zip(row, other)]
