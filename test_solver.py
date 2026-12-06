import json
from pathlib import Path
import unittest
from language import Model, PuzzleError, Expr
from solver import solve, Evaluator, Bounds, compare


def sample():
    p = json.loads(Path(__file__).with_name('example.json').read_text())
    p['person_meta'] = {'Alice': {'gender':'female','tags':['visitor']}, 'Bob': {'gender':'male','tags':['keeper']},
                        'Carol': {'gender':'female','tags':['visitor']}, 'Dan': {'gender':'male','tags':['keeper']}}
    p['room_meta'] = {'bedroom': {'number':1,'tags':['area']}, 'study': {'number':2,'tags':['area']}, 'lounge': {'number':3,'tags':['area']}}
    return p


class SolverTests(unittest.TestCase):
    def setUp(self): self.p = sample()

    def test_example_unique(self):
        r = solve(self.p)
        self.assertEqual(r['status'], 'unique')
        self.assertEqual(r['solutions'][0]['killer'], 'Carol')
        self.assertEqual(r['solutions'][0]['positions'], {'Alice':[1,1], 'Bob':[2,3], 'Carol':[3,4], 'Dan':[4,2]})
        self.assertTrue(all(c['satisfied'] for c in r['solutions'][0]['clue_checks']))

    def test_fixed_rules_cannot_be_disabled(self):
        self.p['rules'] = dict(one_per_row=False, one_per_col=False, murder_rule=False)
        self.assertEqual(solve(self.p)['status'], 'unique')
        self.p['cols'] = 5
        with self.assertRaises(PuzzleError): Model(self.p)

    def test_contradiction(self):
        self.p['clues'] += '\nat(Alice, 4, 4)'
        self.assertEqual(solve(self.p)['status'], 'unsatisfiable')

    def test_multiple(self):
        self.p['clues'] = ''
        self.assertEqual(solve(self.p)['status'], 'multiple')

    def test_limit_is_not_a_proof(self):
        self.assertEqual(solve(self.p, node_limit=0)['status'], 'incomplete')
        self.assertEqual(solve(self.p, seconds=0)['status'], 'incomplete')

    def test_unsafe_and_invalid_input(self):
        for text in ["__import__('os')", 'at(Alice, 0, 1)', 'on(Alice, missing)', 'at(Alice, True, 1)',
                     'at(Alice, 1+1, 1)', 'in_room(Alice, bedroom).__class__', 'eq(row(Alice), bedroom)',
                     'mod(row(Alice), 0)', 'eq(1, True)', 'exists(Alice, people, true)', 'count(x, people, true)',
                     'forall(x, people, exists(x, people, true))']:
            with self.subTest(text=text):
                self.p['clues'] = text
                with self.assertRaises(PuzzleError): Model(self.p)

    def test_blocked_and_wall(self):
        self.p['cells'][0]['blocked'] = True
        self.assertEqual(solve(self.p)['status'], 'unsatisfiable')
        self.p = sample(); self.p['walls'] = [[0,4]]
        self.assertEqual(solve(self.p)['status'], 'unsatisfiable')

    def test_bad_map(self):
        for edit in [lambda p:p.update(walls=None),lambda p:p.update(objects=None),lambda p:p.update(person_meta=[]),
                     lambda p:p['objects'].append(dict(id='overlap',kind='bed',cells=[0],occupiable=True))]:
            p=sample(); edit(p)
            with self.assertRaises(PuzzleError): Model(p)

    def test_v2_clues_solve(self):
        self.p['clues'] += '\nin_row(Dan, 4)\nin_column(Bob, 3)\nalone(Alice)\nexists(w, women, alone_with(Dan,w))\neq(count(p, people, on_any(p,chair)),1)'
        self.assertEqual(solve(self.p)['status'], 'unique')



    def test_reported_column_regression(self):
        self.p['clues']='in_column(Bob,3)\nin_row(Dan,4)'
        r=solve(self.p)
        self.assertTrue(r['solutions'])
        for solution in r['solutions']:
            self.assertEqual(solution['positions']['Bob'][1],3)
            self.assertEqual(solution['positions']['Dan'][0],4)
            self.assertTrue(all(c['satisfied'] for c in solution['clue_checks']))
        self.assertEqual(r['clue_count'],2)


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.p = sample()
        self.positions = {'Alice':0,'Bob':6,'Carol':11,'Dan':13}

    def value(self, source, positions=None):
        self.p['clues'] = source
        m=Model(self.p)
        return Evaluator(m).evaluate(m.clues[0], self.positions if positions is None else positions, 'Carol')

    def test_bound_witness_cannot_change_identity(self):
        self.assertFalse(self.value('exists(x, men, and_(alone_with(Carol,x), on_any(x,chair)))'))
        self.assertTrue(self.value('and_(exists(x, men, alone_with(Carol,x)), exists(y, men, on_any(y,chair)))'))

    def test_count_and_nested_room_terms(self):
        self.assertTrue(self.value('eq(count(w, women, same_room(w,Dan)),1)'))
        self.assertTrue(self.value('eq(occupants(room_of(Dan)),2)'))
        self.assertFalse(self.value('forall(r, rooms, forall(s, rooms, implies(ne(r,s), ne(occupants(r),occupants(s)))))'))

    def test_tags_and_quantifiers(self):
        self.assertTrue(self.value('forall(p, people_tag(keeper), in_column(p,column(p)))'))
        self.assertTrue(self.value('exists(r, rooms_tag(area), and_(even(room_number(r)),eq(occupants(r),1)))'))
        self.assertTrue(self.value('has_tag(Bob,keeper)'))
        self.assertTrue(self.value('room_has_tag(study,area)'))

    def test_empty_collections(self):
        self.assertFalse(self.value('exists(o, objects_of(cactus), on(Alice,o))'))
        self.assertTrue(self.value('forall(o, objects_of(cactus), on(Alice,o))'))
        self.assertTrue(self.value('eq(count(o, objects_of(cactus), on(Alice,o)),0)'))
        with self.assertRaises(PuzzleError): self.value('exists(o, objects_of(cactus), invented(o))')

    def test_direction_semantics(self):
        self.assertTrue(self.value('offset(Alice,Dan,-3,-1)'))
        self.assertTrue(self.value('northwest_of(Alice,Dan)'))
        self.assertTrue(self.value('eq(row(Carol),sub(row(Dan),1))'))
        self.assertFalse(self.value('immediately_south_of(Dan,Carol)'))

    def test_unknown_gender_and_missing_room_number(self):
        self.p['person_meta']['Alice']['gender']='unknown'
        with self.assertRaises(PuzzleError): self.value('exists(w,women,true)')
        self.p=sample();del self.p['room_meta']['study']['number']
        with self.assertRaises(PuzzleError): self.value('odd(room_number(room_of(Bob)))')

    def test_partial_truth_is_sound(self):
        self.assertIsNone(self.value('not(same_room(Alice,Bob))',{'Alice':0}))
        self.assertIsNone(self.value('eq(count(p,people,in_room(p,bedroom)),1)',{'Alice':0}))
        self.assertFalse(self.value('eq(count(p,people,in_room(p,bedroom)),0)',{'Alice':0}))
        self.assertIsNone(self.value('alone(Alice)',{'Alice':0}))
        self.assertFalse(self.value('alone(Alice)',{'Alice':0,'Bob':1}))

    def test_empty_and_distinct_objects(self):
        self.assertTrue(self.value('on_any(Dan,empty)'))
        self.assertFalse(self.value('on_any(Alice,empty)'))
        self.p['objects'][1]['cells']=[4,5]
        self.assertTrue(self.value('eq(adjacent_objects(Alice,plant),1)'))

    def test_literal_keywords_are_not_rewritten(self):
        self.p['clues']="not(on_any(Alice, 'chair')) # note"
        self.assertTrue(self.value(self.p['clues']))

    def test_arithmetic_and_members(self):
        self.assertTrue(self.value('eq(add(abs_(sub(row(Alice),row(Dan))),1),4)'))
        self.assertTrue(self.value('eq(mod(row(Dan),2),0)'))
        self.assertTrue(self.value('forall(p,members(Alice,Alice,Bob),ne(p,Dan))'))

    def test_expansion_budget(self):
        with self.assertRaises(PuzzleError):
            self.value('forall(a,people,forall(b,people,forall(c,people,forall(d,people,forall(e,people,forall(f,people,forall(g,people,forall(h,people,true))))))))')

    def test_interval_comparisons(self):
        self.assertIsNone(compare('eq',Bounds(1,3),2))
        self.assertFalse(compare('eq',Bounds(1,3),0))
        self.assertTrue(compare('ge',Bounds(1,3),1))
        self.assertFalse(compare('lt',Bounds(1,3),1))


if __name__=='__main__': unittest.main()
