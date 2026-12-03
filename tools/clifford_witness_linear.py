"""GF(2) witness construction and independent checking for Clifford research.

Vectors are nonnegative integer bitsets, least-significant bit first.
The producer may eliminate columns; checkers only evaluate equations on the
given columns. This proves the checked algebraic claims, not attribution or
execution provenance.
"""

MAX_LINEAR_WIDTH = 1000
MAX_LINEAR_COLUMNS = 1000


def _charge(budget, amount):
    if budget is not None:
        budget.take(amount)


def _word(value, width, name):
    if type(value) is not int or value < 0 or value.bit_length() > width:
        raise ValueError(f"invalid {name} bitset")
    return value


def _shape(columns, width):
    if type(width) is not int or not 0 <= width <= MAX_LINEAR_WIDTH:
        raise ValueError("invalid linear witness width")
    if type(columns) not in (list, tuple) or len(columns) > MAX_LINEAR_COLUMNS:
        raise ValueError("invalid linear witness columns")


def _validated_problem(columns, width, budget):
    _shape(columns, width)
    _charge(budget, len(columns))
    for value in columns:
        _word(value, width, "linear column")


def _indices(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def _dot(left, right):
    return (left & right).bit_count() & 1


def _combine(columns, mask, budget):
    _charge(budget, mask.bit_count())
    result = 0
    for i in _indices(mask):
        result ^= columns[i]
    return result


def _axis_union(columns):
    """OR of distinct one-hot columns, or None if general pairing is needed."""
    union = 0
    for column in columns:
        if not column or column & (column - 1) or column & union:
            return None
        union |= column
    return union


def _disjoint_dual(columns):
    """A one-hot dual when nonzero column supports are pairwise disjoint."""
    occupied = 0
    dual = []
    for column in columns:
        if not column or column & occupied:
            return None
        occupied |= column
        dual.append(column & -column)
    return dual


class _SpanFactor:
    """Producer-only triangular records of original-column combinations."""

    __slots__ = ("_width", "_count", "_rows", "_ascending", "_budget", "_union")

    def __init__(self, width, budget):
        self._width = width
        self._count = 0
        self._rows = {}
        self._ascending = None
        self._budget = budget
        self._union = 0

    def _resolve_budget(self, budget):
        return self._budget if budget is None else budget

    def _reduce(self, target, budget):
        coordinates = 0
        while target:
            _charge(budget, 1)
            pivot = target.bit_length() - 1
            found = self._rows.get(pivot)
            if found is None:
                break
            row, combination = found
            target ^= row
            coordinates ^= combination
        return target, coordinates

    def _insert(self, column, budget):
        _word(column, self._width, "linear column")
        if self._count >= MAX_LINEAR_COLUMNS:
            raise ValueError("linear witness column limit exceeded")
        _charge(budget, 1)
        index = self._count
        remainder, combination = self._reduce(column, budget)
        if remainder:
            self._rows[remainder.bit_length() - 1] = remainder, combination ^ (1 << index)
            self._ascending = None
        self._count += 1
        self._union |= column
        return None if remainder else combination

    def append(self, column, budget=None):
        """Append one column to the existing order without refactoring prior columns."""
        self._insert(column, self._resolve_budget(budget))
        return self

    def _ordered_pivots(self, budget):
        if self._ascending is None:
            count = len(self._rows)
            _charge(budget, count * max(1, count.bit_length()))
            self._ascending = tuple(sorted(self._rows))
        return self._ascending

    def _dual(self, coordinate_bit, free_mask, budget):
        # Pivot-index order is increasing, hence all non-leading row bits that
        # need a pivot assignment have already been set. Free positions stay fixed.
        mask = free_mask
        pivots = self._ordered_pivots(budget)
        _charge(budget, len(pivots))
        for pivot in pivots:
            row, combination = self._rows[pivot]
            if _dot(mask, row) ^ int(bool(combination & coordinate_bit)):
                mask ^= 1 << pivot
        return mask

    def witness(self, target, budget=None):
        """[1, coordinates] for membership; [0, annihilator] otherwise."""
        _word(target, self._width, "linear target")
        budget = self._resolve_budget(budget)
        _charge(budget, 1)
        remainder, coordinates = self._reduce(target, budget)
        if not remainder:
            return [1, coordinates]
        # The highest remaining coordinate is not a pivot. All selected bits
        # below it stay zero in the homogeneous dual solve, so the dual pairs
        # to 1 with the remainder and to 0 with every column in the span.
        free = 1 << (remainder.bit_length() - 1)
        return [0, self._dual(0, free, budget) if self._union & free else free]


def make_span(columns, width, budget=None):
    """Eliminate once on the producer side, preserving original input indexing."""
    _shape(columns, width)
    factor = _SpanFactor(width, budget)
    for column in columns:
        factor._insert(column, budget)
    return factor


def check_span(columns, width, target, witness, budget):
    """Check exactly one membership or separation equation; never solve."""
    _shape(columns, width)
    _word(target, width, "linear target")
    if type(witness) is not list or len(witness) != 2:
        raise ValueError("invalid linear span witness shape")
    kind, mask = witness
    if type(kind) is not int or kind not in (0, 1):
        raise ValueError("invalid linear span witness kind")
    _word(mask, len(columns) if kind else width, "linear witness")
    _charge(budget, 1)
    _validated_problem(columns, width, budget)
    if kind:
        if _combine(columns, mask, budget) != target:
            raise ValueError("linear membership witness does not recompose target")
        return mask
    if not _dot(mask, target):
        raise ValueError("linear separation witness does not detect target")
    _charge(budget, len(columns))
    if any(_dot(mask, value) for value in columns):
        raise ValueError("linear separation witness does not annihilate every column")
    return None


def make_projection(columns, width, budget=None):
    """Return factor and [basis indices, dual masks, nonbasis coordinates]."""
    _shape(columns, width)
    factor = _SpanFactor(width, budget)
    indices = []
    dependent_original = []
    for i, column in enumerate(columns):
        coordinates = factor._insert(column, budget)
        if coordinates is None:
            indices.append(i)
        else:
            dependent_original.append(coordinates)

    basis = [columns[i] for i in indices]
    _charge(budget, len(basis))
    dual = _disjoint_dual(basis)
    if dual is None:
        dual = [factor._dual(1 << i, 0, budget) for i in indices]
    compact_index = {column_index: bit for bit, column_index in enumerate(indices)}
    _charge(budget, len(indices) + len(dependent_original))
    dependent = []
    for coordinates in dependent_original:
        _charge(budget, coordinates.bit_count())
        mask = 0
        for index in _indices(coordinates):
            mask |= 1 << compact_index[index]
        dependent.append(mask)
    return factor, [indices, dual, dependent]


def check_projection(columns, width, proof, budget):
    """Check rank from an identity pairing and recompositions; never eliminate."""
    _shape(columns, width)
    if type(proof) is not list or len(proof) != 3:
        raise ValueError("invalid projection witness shape")
    indices, dual, dependent = proof
    if any(type(part) is not list for part in proof):
        raise ValueError("invalid projection witness sequences")
    rank = len(indices)
    if (rank > min(len(columns), width) or len(dual) != rank
            or len(dependent) != len(columns) - rank):
        raise ValueError("invalid projection witness counts")

    _validated_problem(columns, width, budget)
    _charge(budget, 1 + len(columns) + rank)
    basis = []
    prior = -1
    for index in indices:
        if type(index) is not int or not prior < index < len(columns):
            raise ValueError("invalid projection basis index order or range")
        basis.append(columns[index])
        prior = index
    for mask in dual:
        _word(mask, width, "projection dual")
    for mask in dependent:
        _word(mask, rank, "projection coordinate")

    axes = _axis_union(basis)
    if axes is not None:
        # A mask's intersection with all selected axes contains its complete
        # row of dot products. Distinctness prevents a duplicated axis passing.
        _charge(budget, rank)
        if any((mask & axes) != value for mask, value in zip(dual, basis)):
            raise ValueError("projection dual pairing is not identity")
    else:
        _charge(budget, rank)
        dual_axes = _axis_union(dual)
        if dual_axes is not None:
            _charge(budget, rank)
            if any((value & dual_axes) != mask for value, mask in zip(basis, dual)):
                raise ValueError("projection dual pairing is not identity")
        else:
            _charge(budget, rank * rank)
            for i, mask in enumerate(dual):
                if any(_dot(mask, value) != (i == j) for j, value in enumerate(basis)):
                    raise ValueError("projection dual pairing is not identity")

    index_set = set(indices)
    cursor = 0
    for i, value in enumerate(columns):
        if i not in index_set:
            if _combine(basis, dependent[cursor], budget) != value:
                raise ValueError("projection witness does not span every column")
            cursor += 1
    return rank
