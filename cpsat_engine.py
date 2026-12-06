"""Compile the existing typed DSL into fully reified CP-SAT constraints."""
import time
from ortools.sat.python import cp_model
from language import Model, Expr, lit, PuzzleError
from verifier import Evaluator


class Compiler:
    def __init__(self, m):
        self.m=m; self.cp=cp_model.CpModel(); self.cache={}; self.ev=Evaluator(m)
        self.killer=self.cp.new_int_var(0,len(m.people)-1,'killer')
        self.cp.add(self.killer!=m.people.index(m.victim))
        allowed=[i for i,c in enumerate(m.cells) if not c.get('blocked',False) and not any(i in o['cells'] and not o.get('occupiable',False) for o in m.objects)]
        if not allowed: allowed=[0];self.cp.add(False)
        self.positions=[self.cp.new_int_var_from_domain(cp_model.Domain.from_values(allowed),p) for p in m.people]
        self.rows=[self.lookup(v,[i//m.cols+1 for i in range(len(m.cells))]) for v in self.positions]
        self.cols=[self.lookup(v,[i%m.cols+1 for i in range(len(m.cells))]) for v in self.positions]
        self.roomids=[self.lookup(v,[m.rooms.index(c['room']) for c in m.cells]) for v in self.positions]
        self.cp.add_all_different(self.rows);self.cp.add_all_different(self.cols)

    def var(self,low=-10**12,high=10**12): return self.cp.new_int_var(low,high,'')
    def lookup(self,index,values):
        if isinstance(index,int): return values[index]
        out=self.var(0,1) if all(isinstance(v,(int,bool)) and 0<=v<=1 for v in values) else self.var()
        self.cp.add_element(index,values,out);return out
    def boolean(self,v):return self.cp.new_constant(int(v)) if isinstance(v,(int,bool)) else v
    def cmp(self,op,a,b):
        if isinstance(a,str) or isinstance(b,str):
            if op not in ('eq','ne'):raise PuzzleError('Invalid string comparison.')
            return self.boolean((a==b) if op=='eq' else (a!=b))
        out=self.cp.new_bool_var('')
        expressions={'eq':lambda:a==b,'ne':lambda:a!=b,'lt':lambda:a<b,'le':lambda:a<=b,'gt':lambda:a>b,'ge':lambda:a>=b}
        inverse={'eq':'ne','ne':'eq','lt':'ge','le':'gt','gt':'le','ge':'lt'}
        self.cp.add(expressions[op]()).only_enforce_if(out)
        self.cp.add(expressions[inverse[op]]()).only_enforce_if(out.Not())
        return out
    def logic(self,op,args):
        args=[self.boolean(a) for a in args];out=self.cp.new_bool_var('')
        if op=='and_':
            self.cp.add_bool_and(args).only_enforce_if(out)
            self.cp.add_bool_or([a.Not() for a in args]).only_enforce_if(out.Not())
        else:
            self.cp.add_bool_or(args).only_enforce_if(out)
            self.cp.add_bool_and([a.Not() for a in args]).only_enforce_if(out.Not())
        return out
    def position(self,p): return self.lookup(p,self.positions)
    def row(self,p):return self.lookup(p,self.rows)
    def col(self,p):return self.lookup(p,self.cols)
    def room(self,p):return self.lookup(p,self.roomids)
    def occupancy(self,r):return sum(self.cmp('eq',v,r) for v in self.roomids)
    def compile(self,e):
        if e not in self.cache:self.cache[e]=self.build(e)
        return self.cache[e]
    def build(self,e):
        n=e.op;m=self.m
        if n=='literal':
            v=e.args[0]
            if e.type=='person':return self.killer if v=='Killer' else m.people.index(m.victim if v=='Victim' else v)
            if e.type=='room':return m.rooms.index(v)
            return v
        a=[self.compile(x) for x in e.args]
        if n in ('and_','or_'):return self.logic(n,a)
        if n=='not_':return self.boolean(a[0]).Not()
        if n=='implies':return self.logic('or_',[self.boolean(a[0]).Not(),a[1]])
        if n=='sum_':return sum(a)
        if n in ('eq','ne','lt','le','gt','ge'):return self.cmp(n,*a)
        if n=='add':return a[0]+a[1]
        if n=='sub':return a[0]-a[1]
        if n=='abs_':
            v=self.var(0,10**12);self.cp.add_abs_equality(v,a[0]);return v
        if n in ('mod','odd','even'):
            divisor=a[1] if n=='mod' else 2
            rem=self.var(0,divisor-1);quot=self.var();self.cp.add(a[0]==quot*divisor+rem)
            return rem if n=='mod' else self.cmp('eq',rem,1 if n=='odd' else 0)
        if n=='row':return self.row(a[0])
        if n=='column':return self.col(a[0])
        if n=='room_of':return self.room(a[0])
        if n=='room_number':return self.lookup(a[0],[m.room_meta[r].get('number',0) or 0 for r in m.rooms])
        if n=='occupants':return self.occupancy(a[0])
        if n=='has_tag':return self.lookup(a[0],[int(a[1] in m.person_meta[p]['tags']) for p in m.people])
        if n=='room_has_tag':return self.lookup(a[0],[int(a[1] in m.room_meta[r]['tags']) for r in m.rooms])
        if n=='object_in_room':return self.lookup(a[1],[int(any(m.cells[i]['room']==r for i in m.by_id[a[0]]['cells'])) for r in m.rooms])
        if n=='in_row':return self.cmp('eq',self.row(a[0]),a[1])
        if n=='in_column':return self.cmp('eq',self.col(a[0]),a[1])
        if n=='in_room':return self.cmp('eq',self.room(a[0]),a[1])
        if n=='at':return self.logic('and_',[self.cmp('eq',self.row(a[0]),a[1]),self.cmp('eq',self.col(a[0]),a[2])])
        if n=='alone':return self.cmp('eq',self.occupancy(self.room(a[0])),1)
        if n=='alone_with':return self.logic('and_',[self.cmp('ne',a[0],a[1]),self.cmp('eq',self.room(a[0]),self.room(a[1])),self.cmp('eq',self.occupancy(self.room(a[0])),2)])
        if n in ('on','on_any','next_to','next_to_any','touching8','adjacent_objects','same_row_as_object','same_column_as_object'):
            # Unary geometry is precomputed with the independent interpreter.
            predicate=Expr(n,e.type,(lit('person',m.people[0]),)+e.args[1:])
            values=[int(self.ev.evaluate(predicate,{m.people[0]:i},m.people[-1])) for i in range(len(m.cells))]
            return self.lookup(self.position(a[0]),values)
        r,s=self.row(a[0]),self.row(a[1]);c,d=self.col(a[0]),self.col(a[1])
        if n=='same_room':return self.cmp('eq',self.room(a[0]),self.room(a[1]))
        if n=='same_row':return self.cmp('eq',r,s)
        if n=='same_column':return self.cmp('eq',c,d)
        if n in ('north_of','south_of'):return self.cmp('lt' if n=='north_of' else 'gt',r,s)
        if n in ('west_of','east_of'):return self.cmp('lt' if n=='west_of' else 'gt',c,d)
        if n in ('northwest_of','northeast_of','southwest_of','southeast_of'):
            return self.logic('and_',[self.cmp('lt' if n.startswith('north') else 'gt',r,s),self.cmp('lt' if 'west' in n else 'gt',c,d)])
        if n=='directly_south_of':return self.logic('and_',[self.cmp('gt',r,s),self.cmp('eq',c,d)])
        if n=='immediately_south_of':return self.logic('and_',[self.cmp('eq',r,s+1),self.cmp('eq',c,d)])
        if n=='offset':return self.logic('and_',[self.cmp('eq',r,s+a[2]),self.cmp('eq',c,d+a[3])])
        raise PuzzleError('CP-SAT compiler does not support '+n)


def solve(data,seconds=8,node_limit=250000):
    start=time.monotonic();m=Model(data);compiler=Compiler(m)
    for expr in m.clues:compiler.cp.add(compiler.compile(expr)==1)
    validation=compiler.cp.validate()
    if validation:raise PuzzleError('Invalid CP-SAT model: '+validation)
    solutions=[];branches=0;status='incomplete'
    if node_limit<=0:seconds=0
    for attempt in range(2):
        remaining=seconds-(time.monotonic()-start)
        if remaining<=0:break
        solver=cp_model.CpSolver();solver.parameters.max_time_in_seconds=remaining;solver.parameters.num_search_workers=1
        solver.parameters.max_number_of_conflicts=node_limit
        code=solver.solve(compiler.cp);branches+=solver.num_branches
        if code==cp_model.INFEASIBLE:
            status='unique' if solutions else 'unsatisfiable';break
        if code==cp_model.MODEL_INVALID:raise PuzzleError('CP-SAT rejected the compiled model.')
        if code not in (cp_model.OPTIMAL,cp_model.FEASIBLE):break
        values=[solver.value(v) for v in compiler.positions];killer=m.people[solver.value(compiler.killer)]
        assignment=dict(zip(m.people,values));check=Evaluator(m)
        if not all(check.evaluate(expr,assignment,killer) is True for expr in m.clues):raise PuzzleError('Independent verification failed for a CP-SAT candidate.')
        checks=[{'line':line,'clue':m.source.splitlines()[line-1],'satisfied':True} for line in m.lines]
        solutions.append({'killer':killer,'positions':{p:[i//m.cols+1,i%m.cols+1] for p,i in assignment.items()},'clue_checks':checks})
        compiler.cp.add_forbidden_assignments(compiler.positions+[compiler.killer],[values+[m.people.index(killer)]])
        if len(solutions)==2:status='multiple'
    return {'engine':'CP-SAT','status':status,'solutions':solutions,'clue_count':len(m.lines),'nodes':branches,'elapsed':round(time.monotonic()-start,3),
            'message':{'unique':'Exactly one complete solution exists, including the killer identity.','multiple':'At least two complete solutions exist; only two are shown.','unsatisfiable':'No solution satisfies all clues and fixed rules.','incomplete':'Search limit reached. Uniqueness and impossibility have not been established.'}[status]}
