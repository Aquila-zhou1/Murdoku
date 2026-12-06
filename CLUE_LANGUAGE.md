# Formal clue language v2

One boolean expression per line. `#` starts a comment outside a string. Blank lines are ignored. Expressions may nest on one line. Names are case-sensitive. Calls are parsed as data, never executed. No Python operators, assignments, attributes, imports, lists, or comprehensions. Nesting is limited to 16 levels and total expansion to 30,000 nodes. Simplify very large quantified expressions.

## Always-on rules

One map only. Exactly one person per row and per column; therefore the map must be square and the number of people, including the victim, must equal its size. Everyone occupies a distinct legal cell. The victim shares a room with exactly one other person, the killer. These rules cannot be switched off, including in imported files.

Coordinates start at (1,1) in the top-left. South increases the row; east increases the column. A person occupies one cell, including on multi-cell furniture. Objects have unique IDs and a kind. Furniture type alone does not determine occupiability: each object stores an occupiable flag. Uncovered cells have implicit kind `empty`. Empty cells are independently empty, not one large object. Unavailable cells can also be blocked independently of furniture.

Different room IDs form walls. Optional imported interior walls also block adjacency. Cells with the same room ID count as one room even when disconnected. Direction comparisons ignore walls. Ordinary `beside` is orthogonal adjacency within the same room; do not translate it to diagonal adjacency. For multi-cell furniture, adjacency means adjacent to at least one footprint cell, outside the target footprint. Object counts count IDs, not touched footprint cells. Empty neighbors count individual empty cells. Windows/doors that lie on an edge rather than a cell need an explicitly agreed map representation; never silently approximate an edge object as a cell.

## Entity names, types, and collections

Person names, room IDs, object IDs, kinds, and tags use letters, digits, underscores, starting with a letter or underscore, up to 40 characters. Reserved: `Victim`, `Killer`, `not`, `and`, `or`, `people`, `men`, `women`, `rooms`, `objects`, `true`, `false`. `Victim` and `Killer` are person aliases. A literal name may be bare or quoted. Avoid reusing one name for entities of different types, particularly in equality or `members`.

Static collections:

- `people`: everyone, including victim.
- `men`, `women`: everyone whose explicitly entered gender is male/female. Every person's gender must be known before either collection can be used. Never guess genders from names or portraits.
- `rooms`, `objects`: all actual room IDs or explicit object IDs. Implicit empty cells are not in `objects`.
- `people_tag(visitor)`, `rooms_tag(habitat)`, `objects_of(chair)`: filter by a configured tag or furniture kind. Tags must already occur in metadata. Tags denote complete, user-entered classifications; an absent tag means nonmembership.
- `members(Alice, Bob)`: a concrete, deduplicated collection of one entity type; cannot use Victim/Killer aliases or bound variables here.

Quantifiers bind a fresh variable over a static collection. Variables cannot shadow other variables or entity names. The same variable always refers to the same entity throughout its body:

```text
exists(x, men, and_(ne(x, Carly), alone_with(Carly, x), on_any(Carly, chair), on_any(x, chair)))
forall(x, people, implies(ne(x, Aaliyah), not(next_to_any(x, shelf))))
eq(count(x, people, next_to_any(x, shelf)), 1)
```

`exists(variable, collection, boolean)` means at least one matching entity. `forall(variable, collection, boolean)` means every entity. `count(variable, collection, boolean)` is an integer counting matching entities. An empty collection gives false, true, and zero respectively (its body must still be well typed). The three functions compose with ordinary predicates, logic, and comparisons. Explicitly exclude the subject when the original says 'another', 'someone else', or 'with a person'. `same_room(Alice,Alice)` is true and cannot express companionship. `alone_with` already excludes self.

## Boolean composition and comparison

`and_(condition, condition, ...)`, `or_(condition, condition, ...)` require at least two boolean arguments. `and(...)` and `or(...)` are aliases. `not(condition)` / `not_(condition)` takes one. `implies(condition, condition)` is logical implication. `true` and `false` are boolean literals.

`eq(a,b)`, `ne(a,b)` compare same-typed values: integers, people, rooms, objects, or booleans. `lt(a,b)`, `le(a,b)`, `gt(a,b)`, `ge(a,b)` compare integers. Comparisons are expressions, not Python operators.

## Position and room predicates

```text
at(Alice, 2, 4)
in_row(Dave, 4)
in_column(Eli, 3)
in_room(Bastian, living_room)
same_room(Alice, Bob)
same_row(Alice, Bob)
same_column(Alice, Bob)
alone(Gabriella)
alone_with(Victim, Killer)
```

`alone(p)` means room occupancy exactly one. `alone_with(p,q)` means distinct people, same room, no third person. 'With' means same room, not necessarily alone; use `same_room` and exclude self as needed. Do not infer exact occupancy from 'with X and a woman' unless the original explicitly excludes everyone else.

## Object predicates

```text
on(Alice, bed_1)
on_any(Alice, bed)
on_any(Alice, empty)
next_to(Alice, plant_2)
next_to_any(Felicity, plant)
touching8(Alice, plant_2)
object_in_room(plant_2, bedroom)
same_row_as_object(Alice, shark_3)
same_column_as_object(Alice, shark_3)
eq(adjacent_objects(Alice, cactus), 2)
```

`touching8` adds diagonals only if at least one open two-edge route exists around the corner. Furniture does not itself block adjacency. `object_in_room` is true if at least one footprint cell is in the room. Row/column comparisons with an object match any footprint cell and ignore walls. `adjacent_objects(person,kind)` counts distinct orthogonally adjacent objects of that kind; two cells of one cactus object still count as one cactus.

## Directions and exact offsets

`north_of(a,b)`, `south_of(a,b)`, `east_of(a,b)`, `west_of(a,b)` compare only the named coordinate, with no same-line requirement. `northwest_of`, `northeast_of`, `southwest_of`, `southeast_of` require both inequalities and allow any distance.

`directly_south_of(a,b)` means same column and any positive distance south. `immediately_south_of(a,b)` means exactly one cell south in the same column. With the fixed row/column uniqueness rules, two different people cannot satisfy a same-row or same-column condition; those predicates remain available for exact semantic expression and contradiction checking. 'One row north' does NOT imply same column.

`offset(a,b,dr,dc)` means `row(a)=row(b)+dr` AND `column(a)=column(b)+dc`. For a woman one column west and two rows north of Hartley:

```text
exists(w, women, offset(w, Hartley, -2, -1))
```

For one row north, column unrestricted:

```text
eq(row(Alice), sub(row(Bob), 1))
```

## Numeric and room terms

`row(person)`, `column(person)` return integers. `room_of(person)` returns a room, usable wherever a room argument is expected. `occupants(room)` counts everyone in that room. `room_number(room)` returns the user-entered numeric metadata, required on every room that the expression may reference.

Integer arithmetic: `add(a,b)`, `sub(a,b)`, `abs_(a)`, `mod(a, positive_integer_literal)`. `odd(integer)` and `even(integer)` are booleans; zero is even.

```text
eq(occupants(room_of(Carly)), 2)
eq(count(w, women, in_room(w, island_1)), 3)
forall(r, rooms_tag(island), implies(odd(room_number(r)), odd(occupants(r))))
forall(r, rooms_tag(island), implies(even(room_number(r)), even(occupants(r))))
forall(r, rooms_tag(island), forall(s, rooms_tag(island), implies(ne(r,s), ne(occupants(r), occupants(s)))))
forall(r, rooms_tag(habitat), ge(count(p, people_tag(keeper), in_room(p,r)), 1))
forall(p, people_tag(visitor), forall(r, rooms_tag(habitat), not(in_room(p,r))))
```

`has_tag(person,tag)` and `room_has_tag(room,tag)` test static metadata. Tags can model visitor/keeper, noble/outlaw, or other explicitly supplied categories. Unknown classification is not inferred by the translator or solver.

## Examples of complete meaning

Only Aaliyah is beside a shelf:

```text
next_to_any(Aaliyah, shelf)
eq(count(p, people, next_to_any(p, shelf)), 1)
```

Bastian is in the living room with Hartley and some woman; no extra 'alone' assumption:

```text
in_room(Bastian, living_room)
same_room(Bastian, Hartley)
exists(w, women, and_(ne(w, Bastian), ne(w, Hartley), same_room(Bastian, w)))
```

Exactly two people are south of Alice:

```text
eq(count(p, people, south_of(p, Alice)), 2)
```

For new concepts such as line-of-sight, paths, edge-facing objects, or overlapping terrain and furniture not represented in the single furniture layer, request clarification or propose a typed function and the necessary map data. Do not replace them with rough adjacency or invent executable functions. Syntax validation proves only compatibility with this language, not equivalence to natural language or puzzle satisfiability.
