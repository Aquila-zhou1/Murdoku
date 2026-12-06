import json
from pathlib import Path
import unittest
from cpsat_engine import Compiler
from language import Model
from solver import solve,Evaluator
from ortools.sat.python import cp_model
from test_solver import sample


class CPSATTests(unittest.TestCase):
    def test_compiler_matches_interpreter(self):
        p=sample();positions={'Alice':0,'Bob':6,'Carol':11,'Dan':13}
        expressions=[
            'not(same_room(Alice,Bob))','or_(alone(Alice),alone_with(Alice,Bob))',
            'implies(on_any(Bob,chair),alone(Bob))','eq(count(w,women,same_room(w,Dan)),1)',
            'eq(occupants(room_of(Killer)),2)','has_tag(Killer,visitor)',
            'room_has_tag(room_of(Bob),area)','object_in_room(bed1,room_of(Alice))',
            'eq(room_number(room_of(Bob)),2)','eq(adjacent_objects(Alice,plant),1)',
            'on_any(Dan,empty)','same_row_as_object(Alice,bed1)',
            'same_column_as_object(Dan,bed1)','touching8(Alice,plant1)',
            'eq(mod(sub(row(Alice),row(Dan)),2),1)',
            'eq(abs_(sub(column(Alice),column(Dan))),1)',
            'odd(sub(row(Alice),row(Dan)))','even(row(Dan))',
            'northwest_of(Alice,Dan)','northeast_of(Bob,Alice)',
            'southwest_of(Dan,Carol)','southeast_of(Carol,Alice)',
            'offset(Alice,Dan,-3,-1)','immediately_south_of(Dan,Carol)',
            'forall(r,rooms,ge(occupants(r),1))','eq(Killer,Carol)',
            'forall(o,objects_of(cactus),on(Alice,o))']
        for source in expressions:
            with self.subTest(source=source):
                m=Model(dict(p,clues=source));expr=m.clues[0]
                expected=Evaluator(m).evaluate(expr,positions,'Carol')
                compiler=Compiler(m)
                for name,i in positions.items():compiler.cp.add(compiler.positions[m.people.index(name)]==i)
                compiler.cp.add(compiler.killer==m.people.index('Carol'))
                value=compiler.compile(expr)
                compiler.cp.add(value==int(not expected))
                self.assertEqual(cp_model.CpSolver().solve(compiler.cp),cp_model.INFEASIBLE)

    def test_valentines_original_conditions(self):
        p=json.loads(Path('valentines-day.json').read_text());r=solve(p)
        self.assertEqual(r['status'],'unique');self.assertEqual(r['engine'],'CP-SAT')
        s=r['solutions'][0];pos=s['positions'];self.assertEqual(s['killer'],'Felicity')
        self.assertEqual(len({v[0] for v in pos.values()}),9)
        self.assertEqual(len({v[1] for v in pos.values()}),9)
        def room(name):
            row,col=pos[name];return p['cells'][(row-1)*9+col-1]['room']
        def on(name,kind):
            row,col=pos[name];return any(o['kind']==kind and (row-1)*9+col-1 in o['cells'] for o in p['objects'])
        def beside(name,kind):
            row,col=pos[name]
            return any(o['kind']==kind and any(abs(row-(i//9+1))+abs(col-(i%9+1))==1 and p['cells'][i]['room']==room(name) for i in o['cells']) for o in p['objects'])
        self.assertEqual([n for n in pos if beside(n,'shelf')],['Aaliyah'])
        self.assertEqual(room('Bastian'),'LivingRoom');self.assertEqual(room('Hartley'),room('Bastian'))
        women=[n for n in pos if p['person_meta'][n]['gender']=='female']
        self.assertTrue(any(room(w)==room('Bastian') for w in women))
        companions=[n for n in pos if room(n)==room('Carly') and n!='Carly']
        self.assertEqual(len(companions),1);self.assertEqual(p['person_meta'][companions[0]]['gender'],'male')
        self.assertTrue(on('Carly','chair') and on(companions[0],'chair'))
        self.assertEqual(pos['Dave'][0],4);self.assertEqual(pos['Eli'][1],3)
        self.assertTrue(beside('Felicity','plant'))
        self.assertEqual(sum(room(n)==room('Gabuiella') for n in pos),1)
        self.assertTrue(any(pos[w]==[pos['Hartley'][0]-2,pos['Hartley'][1]-1] for w in women))
        self.assertEqual({n for n in pos if room(n)==room('Vernon')},{'Vernon','Felicity'})
        self.assertTrue(all(c['satisfied'] for c in s['clue_checks']))


if __name__=='__main__':unittest.main()
