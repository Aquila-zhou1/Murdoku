"""Finite-domain search with three-valued constraints and count bounds."""
import time
from dataclasses import dataclass
from language import Model, Expr, PuzzleError, lit


class SearchLimit(Exception):
    pass


@dataclass(frozen=True)
class Bounds:
    low: int
    high: int


def compare(op, a, b):
    if a is None or b is None: return None
    if isinstance(a, Bounds) or isinstance(b, Bounds):
        a = a if isinstance(a, Bounds) else Bounds(a, a)
        b = b if isinstance(b, Bounds) else Bounds(b, b)
        if op == 'eq':
            if a.high < b.low or b.high < a.low: return False
            return True if a.low == a.high == b.low == b.high else None
        if op == 'ne':
            val = compare('eq', a, b)
            return None if val is None else not val
        if op == 'lt':
            return True if a.high < b.low else False if a.low >= b.high else None
        if op == 'le':
            return True if a.high <= b.low else False if a.low > b.high else None
        return compare('lt' if op == 'gt' else 'le', b, a)
    return {'eq': lambda: a == b, 'ne': lambda: a != b, 'lt': lambda: a < b,
            'le': lambda: a <= b, 'gt': lambda: a > b, 'ge': lambda: a >= b}[op]()


class Evaluator:
    def __init__(self, model, deadline=float('inf')):
        self.m, self.deadline, self.ticks = model, deadline, 0

    def edge_open(self, a, b):
        return self.m.cells[a]['room'] == self.m.cells[b]['room'] and tuple(sorted((a, b))) not in self.m.walls

    def adjacent(self, a, b, diagonal=False):
        c = self.m.cols
        dr, dc = abs(a // c - b // c), abs(a % c - b % c)
        if dr + dc == 1: return self.edge_open(a, b)
        if diagonal and dr == dc == 1:
            return any(self.edge_open(a, i) and self.edge_open(i, b) for i in (a // c * c + b % c, b // c * c + a % c))
        return False

    def targets(self, kind):
        objs = [o for o in self.m.objects if o['kind'] == kind]
        if kind == 'empty': objs += [{'cells': [i]} for i in self.m.empty_cells]
        return objs

    def evaluate(self, expr, assignment, killer):
        cache = {}
        m, cols = self.m, self.m.cols
        def ev(e):
            self.ticks += 1
            if self.ticks % 128 == 0 and time.monotonic() > self.deadline: raise SearchLimit()
            if e in cache: return cache[e]
            value = run(e)
            cache[e] = value
            return value
        def run(e):
            name = e.op
            if name == 'literal':
                value = e.args[0]
                if e.type == 'person':
                    return killer if value == 'Killer' else m.victim if value == 'Victim' else value
                return value
            if name in ('and_', 'or_'):
                unknown = False
                for child in e.args:
                    val = ev(child)
                    if name == 'and_' and val is False: return False
                    if name == 'or_' and val is True: return True
                    unknown |= val is None
                return None if unknown else name == 'and_'
            if name == 'not_':
                val = ev(e.args[0]); return None if val is None else not val
            if name == 'implies':
                a, b = (ev(x) for x in e.args)
                return True if a is False or b is True else False if a is True and b is False else None
            if name == 'sum_':
                vals = [ev(x) for x in e.args]
                low = sum(v is True for v in vals)
                high = low + sum(v is None for v in vals)
                return low if low == high else Bounds(low, high)
            args = [ev(x) for x in e.args]
            if name in ('eq', 'ne', 'lt', 'le', 'gt', 'ge'): return compare(name, *args)
            if any(a is None for a in args): return None
            if name in ('add', 'sub', 'mod', 'abs_', 'odd', 'even'):
                if any(isinstance(a, Bounds) for a in args): return None
                if name == 'add': return args[0] + args[1]
                if name == 'sub': return args[0] - args[1]
                if name == 'mod': return args[0] % args[1]
                if name == 'abs_': return abs(args[0])
                return args[0] % 2 == (1 if name == 'odd' else 0)
            if name == 'has_tag': return args[1] in m.person_meta[args[0]]['tags']
            if name == 'room_has_tag': return args[1] in m.room_meta[args[0]]['tags']
            if name == 'room_number': return m.room_meta[args[0]]['number']
            if name == 'object_in_room': return any(m.cells[i]['room'] == args[1] for i in m.by_id[args[0]]['cells'])
            if name == 'occupants':
                n = sum(m.cells[i]['room'] == args[0] for i in assignment.values())
                left = len(m.people) - len(assignment)
                return n if not left else Bounds(n, n + left)
            # All remaining functions require a known position for their first person.
            if args[0] not in assignment: return None
            a = assignment[args[0]]
            ar, ac = a // cols + 1, a % cols + 1
            if name == 'row': return ar
            if name == 'column': return ac
            if name == 'room_of': return m.cells[a]['room']
            if name == 'at': return [ar, ac] == args[1:]
            if name == 'in_row': return ar == args[1]
            if name == 'in_column': return ac == args[1]
            if name == 'in_room': return m.cells[a]['room'] == args[1]
            if name == 'alone':
                if any(p != args[0] and m.cells[i]['room'] == m.cells[a]['room'] for p, i in assignment.items()): return False
                return True if len(assignment) == len(m.people) else None
            if name in ('on', 'on_any', 'next_to', 'next_to_any', 'touching8', 'adjacent_objects', 'same_row_as_object', 'same_column_as_object'):
                targets = self.targets(args[1]) if name in ('on_any', 'next_to_any', 'adjacent_objects') else [m.by_id[args[1]]]
                if name in ('on', 'on_any'): return any(a in o['cells'] for o in targets)
                if name == 'same_row_as_object': return any(ar == i // cols + 1 for i in targets[0]['cells'])
                if name == 'same_column_as_object': return any(ac == i % cols + 1 for i in targets[0]['cells'])
                hits = sum(a not in o['cells'] and any(self.adjacent(a, b, name == 'touching8') for b in o['cells']) for o in targets)
                return hits if name == 'adjacent_objects' else hits > 0
            if args[1] not in assignment: return None
            b = assignment[args[1]]
            br, bc = b // cols + 1, b % cols + 1
            if name == 'same_room': return m.cells[a]['room'] == m.cells[b]['room']
            if name == 'alone_with':
                if args[0] == args[1] or m.cells[a]['room'] != m.cells[b]['room']: return False
                if any(p not in args[:2] and m.cells[i]['room'] == m.cells[a]['room'] for p, i in assignment.items()): return False
                return True if len(assignment) == len(m.people) else None
            if name == 'same_row': return ar == br
            if name == 'same_column': return ac == bc
            if name == 'north_of': return ar < br
            if name == 'south_of': return ar > br
            if name == 'east_of': return ac > bc
            if name == 'west_of': return ac < bc
            if name == 'northwest_of': return ar < br and ac < bc
            if name == 'northeast_of': return ar < br and ac > bc
            if name == 'southwest_of': return ar > br and ac < bc
            if name == 'southeast_of': return ar > br and ac > bc
            if name == 'directly_south_of': return ar > br and ac == bc
            if name == 'immediately_south_of': return ar == br + 1 and ac == bc
            if name == 'offset': return ar == br + args[2] and ac == bc + args[3]
            raise AssertionError(name)
        return ev(expr)


def prepare(data):
    return Model(data)

