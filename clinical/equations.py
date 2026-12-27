"""Work out what someone could calculate by combining every exact count given so far.

Example: three groups of people, A = 20, B = 3 and C = 15, and three counts already given.

    A and B       23      1 1 0
    B and C       18      0 1 1
    everyone      38      1 1 1

Subtracting any two counts gives 5, 15 or 20 people. But 23 + 18 - 38 = 3, which is exactly B.

To find that, treat each count as an equation, with one column per group. Groups of 10 or more can
never be part of a small group, so they must cancel out:

    cancel A      0 1 1  and  0 0 1       everyone minus "A and B" leaves C
    cancel C      0 1 0                   B is left alone, with 3 people, so B is exposed

With real data there are thousands of groups, called cells here, but the steps are the same:
cancel the large cells, then search what is left for a sum that describes 1 to 9 people.
"""

from collections import Counter

# Arithmetic modulo a large prime keeps every step exact, which floating point would not.
PRIME = 2**61 - 1
SEARCH_LIMIT = 2_000


class Equations:
    """The counts given so far, and the cells they split everyone into, like the regions of a Venn diagram."""

    def __init__(self, everyone, limit):
        self.limit = limit
        self.cells = [everyone] if everyone else []
        self.cohorts = []

    def with_count(self, cohort):
        """Return the equations as they would stand if this cohort's count were published."""
        result = Equations(0, self.limit)
        result.cells = [part for cell in self.cells for part in (cell & cohort, cell & ~cohort) if part]
        result.cohorts = [*self.cohorts, cohort]
        return result

    def expose_a_small_group(self):
        """Return True when the equations can be combined to count a group of 1 to 9 people.

        If the search runs past SEARCH_LIMIT, the answer is True, because a count that cannot be
        proved safe is not published exactly.
        """
        rows, sizes = self._rows_left_to_search()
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

    def _rows_left_to_search(self):
        """Return (rows as {cell: value}, cell sizes) after cancelling every cell no small group can hold.

        Cells with the same value in every row always end up together, so they count as one cell. That
        can make another cell of 10 or more, so this repeats until nothing changes. Once each row has a
        cell of its own, a small group is a plain sum of rows, so a cell in one row only must be a one.
        """
        rows = [{index: 1 for index, cell in enumerate(self.cells) if cell & cohort} for cohort in self.cohorts]
        sizes = [cell.bit_count() for cell in self.cells]
        separated = False
        while True:
            rows, sizes, columns = _merge_equal_cells(rows, sizes)
            must_cancel = [
                cell for cell, column in enumerate(columns)
                if sizes[cell] >= self.limit or separated and len(column) == 1 and column[0][1] != 1
            ]
            for cell in sorted(must_cancel, key=lambda cell: len(columns[cell])):
                _cancel(rows, cell)
            if not must_cancel:
                if separated:
                    return rows, sizes
                rows, separated = _give_each_row_its_own_cell(rows), True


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
    return rows, list(merged.values()), list(merged)


def _cancel(rows, cell):
    """Use the shortest row that has this cell to remove it from the others. Return that row, taken out."""
    using = [row for row in rows if cell in row]
    if not using:
        return None
    shortest = min(using, key=len)
    rows[:] = [row for row in rows if row is not shortest]
    inverse = pow(shortest[cell], -1, PRIME)
    shortest = {cell: value * inverse % PRIME for cell, value in shortest.items()}
    for row in rows:
        if cell in row:
            _add(row, shortest, -row[cell])
    return shortest


def _give_each_row_its_own_cell(rows):
    """Return equal equations in which every row has a one in a cell that no other row touches."""
    finished = []
    while any(rows):
        cell = next(iter(next(filter(None, rows))))
        used = _cancel(rows, cell)
        for row in finished:
            if cell in row:
                _add(row, used, -row[cell])
        finished.append(used)
    return finished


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
