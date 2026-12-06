"""Typed, bounded clue DSL. ASTs are interpreted as data; never eval/exec."""
import ast
import re
from dataclasses import dataclass


class PuzzleError(ValueError):
    pass


FURNITURE = {
    'empty': True, 'chair': True, 'bed': True, 'car': True, 'carpet': True,
    'path': True, 'sand': True, 'water': True, 'tee': True, 'flag': True,
    'cart': True, 'plant': False, 'shelf': False, 'table': False, 'tv': False,
    'window': False, 'door': False, 'register': False, 'tree': False,
    'cactus': False, 'animal': False, 'boulder': False, 'house': True,
}
FIXED_RULES = dict(one_per_row=True, one_per_col=True, murder_rule=True)
RESERVED = {'Victim', 'Killer', 'not', 'and', 'or', 'people', 'men', 'women', 'rooms', 'objects', 'true', 'false'}


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,39}', value) and value not in RESERVED


@dataclass(frozen=True)
class Expr:
    op: str
    type: str
    args: tuple


def lit(kind, value):
    return Expr('literal', kind, (value,))


PREDICATES = {
    'at': ('person', 'int', 'int'), 'in_row': ('person', 'int'),
    'in_column': ('person', 'int'), 'in_room': ('person', 'room'),
    'on': ('person', 'object'), 'on_any': ('person', 'kind'),
    'next_to': ('person', 'object'), 'next_to_any': ('person', 'kind'),
    'touching8': ('person', 'object'), 'same_room': ('person', 'person'),
    'same_row': ('person', 'person'), 'same_column': ('person', 'person'),
    'alone': ('person',), 'alone_with': ('person', 'person'),
    'north_of': ('person', 'person'), 'south_of': ('person', 'person'),
    'east_of': ('person', 'person'), 'west_of': ('person', 'person'),
    'northwest_of': ('person', 'person'), 'northeast_of': ('person', 'person'),
    'southwest_of': ('person', 'person'), 'southeast_of': ('person', 'person'),
    'directly_south_of': ('person', 'person'),
    'immediately_south_of': ('person', 'person'),
    'offset': ('person', 'person', 'int', 'int'),
    'has_tag': ('person', 'tag'), 'room_has_tag': ('room', 'tag'),
    'object_in_room': ('object', 'room'),
    'same_row_as_object': ('person', 'object'), 'same_column_as_object': ('person', 'object'),
}
TERMS = {
    'row': ('int', ('person',)), 'column': ('int', ('person',)),
    'room_of': ('room', ('person',)), 'room_number': ('int', ('room',)),
    'occupants': ('int', ('room',)), 'adjacent_objects': ('int', ('person', 'kind')),
    'add': ('int', ('int', 'int')), 'sub': ('int', ('int', 'int')),
    'mod': ('int', ('int', 'int')), 'abs_': ('int', ('int',)),
    'odd': ('bool', ('int',)), 'even': ('bool', ('int',)),
}


class Model:
    def __init__(self, data, parse_clues=True):
        if not isinstance(data, dict):
            raise PuzzleError('Puzzle must be a JSON object.')
        self.data = data
        self.rows, self.cols = data.get('rows'), data.get('cols')
        if any(type(n) is not int or not 2 <= n <= 16 for n in (self.rows, self.cols)):
            raise PuzzleError('Map dimensions must be integers from 2 to 16.')
        self.people = data.get('people')
        if not isinstance(self.people, list) or not 2 <= len(self.people) <= 16 or not all(identifier(p) for p in self.people) or len(set(self.people)) != len(self.people):
            raise PuzzleError('Use 2–16 distinct person identifiers. Names such as Victim, Killer, people, and rooms are reserved.')
        if self.rows != self.cols or len(self.people) != self.rows:
            raise PuzzleError('The fixed row/column rules require a square map and exactly one person per row (including the victim).')
        self.victim = data.get('victim')
        if self.victim not in self.people:
            raise PuzzleError('Select a victim from the people list.')
        self.cells = data.get('cells')
        if not isinstance(self.cells, list) or len(self.cells) != self.rows * self.cols or any(not isinstance(c, dict) or not identifier(c.get('room')) or type(c.get('blocked', False)) is not bool for c in self.cells):
            raise PuzzleError('Every map cell needs a valid room ID and an optional boolean blocked flag.')
        self.rooms = sorted({c['room'] for c in self.cells})
        self.objects = data.get('objects', [])
        if not isinstance(self.objects, list) or len(self.objects) > 256:
            raise PuzzleError('Invalid furniture list.')
        self.by_id, used = {}, set()
        for obj in self.objects:
            if not isinstance(obj, dict) or not identifier(obj.get('id')) or not identifier(obj.get('kind')):
                raise PuzzleError('Furniture ID and kind must be identifiers.')
            places = obj.get('cells')
            if obj['id'] in self.by_id or not isinstance(places, list) or not places or any(type(i) is not int or not 0 <= i < len(self.cells) for i in places) or len(set(places)) != len(places):
                raise PuzzleError('Furniture must have a unique ID and valid, distinct cell indices.')
            if used.intersection(places):
                raise PuzzleError('Furniture cannot overlap.')
            if type(obj.get('occupiable', False)) is not bool:
                raise PuzzleError('Furniture occupiable must be true or false.')
            used.update(places)
            self.by_id[obj['id']] = obj
        self.empty_cells = set(range(len(self.cells))) - used
        self.kinds = set(FURNITURE) | {o['kind'] for o in self.objects}
        self.walls = set()
        walls = data.get('walls', [])
        if not isinstance(walls, list): raise PuzzleError('Walls must be a list.')
        for e in walls:
            if not isinstance(e, list) or len(e) != 2 or any(type(i) is not int or not 0 <= i < len(self.cells) for i in e):
                raise PuzzleError('Invalid wall edge.')
            a, b = e
            if abs(a // self.cols - b // self.cols) + abs(a % self.cols - b % self.cols) != 1:
                raise PuzzleError('Walls must separate orthogonally adjacent cells.')
            self.walls.add(tuple(sorted(e)))
        self.person_meta = self.metadata(data.get('person_meta', {}), self.people, 'person')
        self.room_meta = self.metadata(data.get('room_meta', {}), self.rooms, 'room')
        self.source = data.get('clues', '')
        if not isinstance(self.source, str) or len(self.source) > 30000:
            raise PuzzleError('Formal clues must be text, at most 30,000 characters.')
        self.work = 0
        self.clues, self.lines = [], []
        if parse_clues:
            for number, text in enumerate(self.source.splitlines(), 1):
                if not text.split('#', 1)[0].strip(): continue
                try:
                    # Rewriting a reserved word is token-aware: quoted identifiers stay unchanged.
                    import io, tokenize
                    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
                    tokens = [t._replace(string={'not': 'not_', 'and': 'and_', 'or': 'or_'}.get(t.string, t.string)) if t.type == tokenize.NAME else t for t in tokens]
                    tree = ast.parse(tokenize.untokenize(tokens), mode='eval').body
                    self.clues.append(self.compile(tree, 'bool', {}, 0))
                    self.lines.append(number)
                except (SyntaxError, RecursionError, tokenize.TokenError, PuzzleError) as exc:
                    raise PuzzleError(f'Line {number}: {exc}') from None
        self.clues.append(Expr('alone_with', 'bool', (lit('person', 'Victim'), lit('person', 'Killer'))))

    @staticmethod
    def metadata(raw, names, kind):
        if not isinstance(raw, dict): raise PuzzleError(f'{kind}_meta must be an object.')
        result = {}
        for name in names:
            m = raw.get(name, {})
            if not isinstance(m, dict): raise PuzzleError(f'Invalid metadata for {name}.')
            tags = m.get('tags', [])
            if not isinstance(tags, list) or not all(identifier(t) for t in tags):
                raise PuzzleError(f'Tags for {name} must be identifiers.')
            if kind == 'person' and m.get('gender', 'unknown') not in ('male', 'female', 'unknown'):
                raise PuzzleError(f'Gender for {name} must be male, female, or unknown.')
            if kind == 'room' and m.get('number') is not None and (type(m['number']) is not int or not 0 <= m['number'] <= 100000):
                raise PuzzleError(f'Room number for {name} must be a nonnegative integer.')
            result[name] = dict(m, tags=tags)
        return result

    def collection(self, node, env, depth):
        if isinstance(node, ast.Name):
            name = node.id
            if name == 'people': return 'person', self.people
            if name == 'rooms': return 'room', self.rooms
            if name == 'objects': return 'object', list(self.by_id)
            if name in ('men', 'women'):
                unknown = [p for p in self.people if self.person_meta[p].get('gender', 'unknown') == 'unknown']
                if unknown: raise PuzzleError('Set every person\'s gender before using men/women: ' + ', '.join(unknown))
                return 'person', [p for p in self.people if self.person_meta[p]['gender'] == ('male' if name == 'men' else 'female')]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name = node.func.id
            if name in ('people_tag', 'rooms_tag', 'objects_of') and len(node.args) == 1:
                target = 'kind' if name == 'objects_of' else 'tag'
                arg = self.compile(node.args[0], target, env, depth + 1)
                value = arg.args[0]
                if name == 'objects_of': return 'object', [o['id'] for o in self.objects if o['kind'] == value]
                meta = self.person_meta if name == 'people_tag' else self.room_meta
                return ('person' if name == 'people_tag' else 'room'), [k for k, v in meta.items() if value in v['tags']]
            if name == 'members' and node.args:
                args = [self.compile(n, None, env, depth + 1) for n in node.args]
                if args[0].type not in ('person', 'room', 'object') or any(a.op != 'literal' or a.type != args[0].type or a.args[0] in ('Victim', 'Killer') for a in args):
                    raise PuzzleError('members(...) needs concrete entities of the same type.')
                return args[0].type, list(dict.fromkeys(a.args[0] for a in args))
        raise PuzzleError('Expected people, men, women, rooms, objects, people_tag(tag), rooms_tag(tag), objects_of(kind), or members(...).')

    def compile(self, node, expected, env, depth):
        self.work += 1
        if depth > 16 or self.work > 30000:
            raise PuzzleError('Clue expansion is too large or deeply nested. Simplify the quantifiers.')
        def checked(expr):
            if expected and expr.type != expected:
                raise PuzzleError(f'Expected {expected}, got {expr.type}.')
            return expr
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) and type(node.operand.value) is int:
            return checked(lit('int', -node.operand.value))
        if isinstance(node, (ast.Name, ast.Constant)):
            value = node.id if isinstance(node, ast.Name) else node.value
            if isinstance(node, ast.Name) and value in env: return checked(env[value])
            if type(value) is int:
                if abs(value) > 100000: raise PuzzleError('Integer is outside the supported range.')
                return checked(lit('int', value))
            if type(value) is bool or value in ('true', 'false'):
                return checked(lit('bool', value is True or value == 'true'))
            if not isinstance(value, str): raise PuzzleError('Unsupported literal.')
            pools = {'person': self.people + ['Victim', 'Killer'], 'room': self.rooms,
                     'object': self.by_id, 'kind': self.kinds,
                     'tag': {t for m in list(self.person_meta.values()) + list(self.room_meta.values()) for t in m['tags']}}
            if expected in pools:
                if value not in pools[expected]: raise PuzzleError(f'Unknown {expected}: {value}.')
                return lit(expected, value)
            found = [k for k in ('person', 'room', 'object') if value in pools[k]]
            if len(found) != 1: raise PuzzleError(f'Unknown or ambiguous entity: {value}. Use a typed predicate.')
            return checked(lit(found[0], value))
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.keywords:
            raise PuzzleError('Use supported function calls only; operators, attributes, indexing, and Python code are not supported.')
        name, ns = node.func.id, node.args
        if name in ('exists', 'forall', 'count'):
            if len(ns) != 3 or not isinstance(ns[0], ast.Name) or not identifier(ns[0].id):
                raise PuzzleError(f'{name}(variable, collection, condition) needs three arguments.')
            var = ns[0].id
            if var in env or var in self.people or var in self.rooms or var in self.by_id:
                raise PuzzleError('Quantifier variables must not shadow another variable or an entity.')
            kind, values = self.collection(ns[1], env, depth)
            # Validate the body even when its collection is empty.
            if not values:
                candidates = {'person': self.people, 'room': self.rooms, 'object': list(self.by_id)}[kind]
                if not candidates: raise PuzzleError('An empty object universe cannot bind a variable; add the objects first.')
                self.compile(ns[2], 'bool', dict(env, **{var: lit(kind, candidates[0])}), depth + 1)
            body = tuple(self.compile(ns[2], 'bool', dict(env, **{var: lit(kind, val)}), depth + 1) for val in values)
            return checked(Expr({'exists': 'or_', 'forall': 'and_', 'count': 'sum_'}[name], 'int' if name == 'count' else 'bool', body))
        if name in ('and_', 'or_', 'not_', 'implies'):
            if (name in ('and_', 'or_') and len(ns) < 2) or (name == 'not_' and len(ns) != 1) or (name == 'implies' and len(ns) != 2):
                raise PuzzleError(f'Wrong number of arguments for {name}.')
            return checked(Expr(name, 'bool', tuple(self.compile(n, 'bool', env, depth + 1) for n in ns)))
        if name in ('eq', 'ne', 'lt', 'le', 'gt', 'ge'):
            if len(ns) != 2: raise PuzzleError(f'{name} requires two arguments.')
            left = self.compile(ns[0], None if name in ('eq', 'ne') else 'int', env, depth + 1)
            right = self.compile(ns[1], left.type, env, depth + 1)
            return checked(Expr(name, 'bool', (left, right)))
        signature = PREDICATES.get(name)
        kind = 'bool'
        if name in TERMS: kind, signature = TERMS[name]
        if signature is None or len(ns) != len(signature):
            raise PuzzleError(f'Unsupported function or wrong argument count: {name}.')
        args = tuple(self.compile(n, t, env, depth + 1) for n, t in zip(ns, signature))
        if name in ('at', 'in_row', 'in_column'):
            limits = (self.rows, self.cols) if name == 'at' else (self.rows if name == 'in_row' else self.cols,)
            for arg, limit in zip(args[1:], limits):
                if arg.op == 'literal' and not 1 <= arg.args[0] <= limit:
                    raise PuzzleError('Coordinate is outside the map.')
        if name == 'mod' and (args[1].op != 'literal' or args[1].args[0] <= 0):
            raise PuzzleError('mod requires a positive integer literal divisor.')
        if name == 'room_number':
            candidates = [args[0].args[0]] if args[0].op == 'literal' else self.rooms
            if any(self.room_meta[r].get('number') is None for r in candidates):
                raise PuzzleError('Set numeric metadata for every room used by room_number().')
        return checked(Expr(name, kind, args))
