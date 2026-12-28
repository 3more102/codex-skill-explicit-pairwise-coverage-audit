"""Native deterministic CLI tests; pair witness oracle scans assignments."""
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

CLI=Path(__file__).resolve().parents[1]/".agents/skills/explicit-pairwise-coverage-audit/scripts/audit.py"
spec=importlib.util.spec_from_file_location("helper",CLI)
helper=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
KEYS=("left_factor","left_level","right_factor","right_level")
CLAIMS=("covered_required_pairs","missing_required_pairs","observed_forbidden_pairs")


def pair(a,x,b,y):
    return dict(zip(KEYS,(a,x,b,y)))


def normalized(p):
    a,x,b,y=(p[k] for k in KEYS)
    return (a,x,b,y) if a<b else (b,y,a,x)


def canonical(items):
    return [pair(*p) for p in sorted(normalized(v) for v in items)]


def observations(rows,p):
    a,x,b,y=(p[k] for k in KEYS)
    return sorted(row["id"] for row in rows if row["levels"][a]==x and row["levels"][b]==y)


def oracle(d):
    rows=d["observed_rows"]
    req=d["required_pairs"]; forbid=d["forbidden_pairs"]
    covered=canonical(p for p in req if observations(rows,p))
    missing=canonical(p for p in req if not observations(rows,p))
    forbidden=canonical(p for p in forbid if observations(rows,p))
    return dict(covered_required_pairs=covered,missing_required_pairs=missing,
                observed_forbidden_pairs=forbidden)


def doc(claim=True):
    d=dict(schema_version=1,factors={"a":["x","y"],"b":["u","v"],"c":["0","1"]},
           required_pairs=[pair("a","x","b","u")],forbidden_pairs=[pair("a","y","c","1")],
           observed_rows=[dict(id="r1",levels={"a":"x","b":"u","c":"0"})])
    if claim: d["claims"]=oracle(d)
    return d


class AuditTest(unittest.TestCase):
    def invoke(self,value=None,raw=None):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"evidence"
            p.write_bytes(raw if raw is not None else json.dumps(value).encode())
            cp=subprocess.run([sys.executable,str(CLI),str(p)],capture_output=True,text=True,timeout=5)
            self.assertEqual(cp.stderr,"")
            return cp.returncode,json.loads(cp.stdout)

    def invalid(self,value=None,raw=None):
        rc,out=self.invoke(value,raw)
        self.assertEqual((rc,out["status"]),(3,"INVALID"))

    def test_complete_pass(self):
        rc,out=self.invoke(doc())
        self.assertEqual((rc,out["distinct_observed_pair_count"],out["unclassified_observed_pair_count"]),(0,3,2))

    def test_reverse_orientation(self):
        d=doc(); d["required_pairs"]=[pair("b","u","a","x")]
        self.assertEqual(self.invoke(d)[0],0)

    def test_missing_required(self):
        d=doc(); d["observed_rows"][0]["levels"]["b"]="v"; d["claims"]=oracle(d)
        rc,out=self.invoke(d)
        self.assertEqual((rc,out["missing_required_pairs"]),(1,canonical(d["required_pairs"])))

    def test_forbidden_witnesses(self):
        d=doc(); d["observed_rows"] += [
            dict(id="z",levels={"a":"y","b":"u","c":"1"}),
            dict(id="a",levels={"a":"y","b":"v","c":"1"})]
        d["claims"]=oracle(d)
        rc,out=self.invoke(d)
        self.assertEqual((rc,out["forbidden_evidence"]),(1,[dict(pair=canonical(d["forbidden_pairs"])[0],row_ids=["a","z"])]))

    def test_repeat_assignments_not_new_coverage(self):
        d=doc(); d["observed_rows"].append(dict(id="r2",levels=d["observed_rows"][0]["levels"]))
        rc,out=self.invoke(d)
        self.assertEqual((rc,out["observed_row_count"],out["distinct_observed_pair_count"]),(0,2,3))

    def test_no_full_cartesian_requirement(self):
        rc,out=self.invoke(doc())
        self.assertEqual(rc,0)
        self.assertEqual(len(out["missing_required_pairs"]),0)
        self.assertEqual(out["unclassified_observed_pair_count"],2)

    def test_absent_claims_review(self):
        rc,out=self.invoke(doc(False))
        self.assertEqual((rc,out["missing_claims"]),(2,list(CLAIMS)))

    def test_partial_claim_review(self):
        d=doc(); del d["claims"]["missing_required_pairs"]
        self.assertEqual(self.invoke(d)[0],2)

    def test_contradiction(self):
        d=doc(); d["claims"]["covered_required_pairs"]=[]
        rc,out=self.invoke(d)
        self.assertEqual((rc,out["contradictions"]),(1,[dict(field="covered_required_pairs",claimed=[],observed=canonical(d["required_pairs"]))]))

    def test_fail_over_review(self):
        d=doc(False); d["observed_rows"]=[]
        self.assertEqual(self.invoke(d)[0],1)

    def test_zero_rows_forbidden_only_review(self):
        d=doc(); d["required_pairs"]=[]; d["observed_rows"]=[]; d["claims"]=oracle(d)
        self.assertEqual(self.invoke(d)[0],2)

    def test_forbidden_only_pass(self):
        d=doc(); d["required_pairs"]=[]; d["claims"]=oracle(d)
        self.assertEqual(self.invoke(d)[0],0)

    def test_seeded_oracle(self):
        rng=random.Random(3701)
        for trial in range(72):
            n=rng.randrange(2,7)
            factors={f"f{i}":["0","1","2"] for i in range(n)}
            names=list(factors)
            # Oracle enumerates potential pair universe only to select test
            # declarations and independently scan observations, not in helper.
            universe=[pair(a,x,b,y) for a in names for b in names if a<b
                      for x in factors[a] for y in factors[b]]
            rng.shuffle(universe)
            required=universe[:rng.randrange(1,min(15,len(universe))+1)]
            remainder=[p for p in universe if p not in required]
            forbidden=remainder[:rng.randrange(0,min(8,len(remainder))+1)]
            rows=[dict(id=f"r{i}",levels={k:rng.choice(v) for k,v in factors.items()})
                  for i in range(rng.randrange(0,18))]
            d=dict(schema_version=1,factors=factors,required_pairs=required,
                   forbidden_pairs=forbidden,observed_rows=rows)
            expected=oracle(d)
            d["claims"]=dict(expected)
            if trial%7==0: del d["claims"]["missing_required_pairs"]
            if trial%11==0: d["claims"]["covered_required_pairs"]=canonical(
                p for p in required if p not in expected["covered_required_pairs"])
            observed=[p for p in universe if observations(rows,p)]
            rc,out=self.invoke(d)
            for key,val in expected.items(): self.assertEqual(out[key],val)
            self.assertEqual(out["distinct_observed_pair_count"],len(observed))
            self.assertEqual(out["unclassified_observed_pair_count"],sum(p not in required and p not in forbidden for p in observed))
            self.assertEqual(out["forbidden_evidence"],[dict(pair=p,row_ids=observations(rows,p)) for p in expected["observed_forbidden_pairs"]])
            contradiction=any(d["claims"][k]!=expected[k] for k in d["claims"])
            self.assertEqual(rc,1 if expected["missing_required_pairs"] or expected["observed_forbidden_pairs"] or contradiction else 2 if trial%7==0 or not rows else 0)

    def test_declaration_required(self):
        d=doc(); d["required_pairs"]=d["forbidden_pairs"]=[]; self.invalid(d)

    def test_overlap_after_reverse_normalization(self):
        d=doc(); d["forbidden_pairs"].append(pair("b","u","a","x")); self.invalid(d)

    def test_duplicate_reversed_pair(self):
        d=doc(); d["required_pairs"].append(pair("b","u","a","x")); self.invalid(d)

    def test_same_factor(self):
        d=doc(); d["required_pairs"]=[pair("a","x","a","y")]; self.invalid(d)

    def test_unknown_factor(self):
        d=doc(); d["required_pairs"][0]["left_factor"]="d"; self.invalid(d)

    def test_unknown_level(self):
        d=doc(); d["required_pairs"][0]["left_level"]="z"; self.invalid(d)

    def test_numeric_level_invalid(self):
        d=doc(); d["observed_rows"][0]["levels"]["c"]=0; self.invalid(d)

    def test_missing_factor_in_row(self):
        d=doc(); del d["observed_rows"][0]["levels"]["c"]; self.invalid(d)

    def test_unknown_factor_in_row(self):
        d=doc(); d["observed_rows"][0]["levels"]["d"]="x"; self.invalid(d)

    def test_duplicate_row_id(self):
        d=doc(); d["observed_rows"]*=2; self.invalid(d)

    def test_duplicate_level(self):
        d=doc(); d["factors"]["a"].append("x"); self.invalid(d)

    def test_invalid_factor_name(self):
        d=doc(); d["factors"]["2bad"]=["x"]; self.invalid(d)

    def test_factor_bound(self):
        d=doc(); d["factors"]={f"f{i}":["x"] for i in range(17)}; self.invalid(d)

    def test_level_bound(self):
        d=doc(); d["factors"]["a"]=[str(i) for i in range(33)]; self.invalid(d)

    def test_row_bound(self):
        d=doc(); d["observed_rows"]=[dict(id=f"r{i}",levels={"a":"x","b":"u","c":"0"}) for i in range(513)]; self.invalid(d)

    def test_missing_declaration_field(self):
        d=doc(); del d["forbidden_pairs"]; self.invalid(d)

    def test_wrong_version(self):
        d=doc(); d["schema_version"]=True; self.invalid(d)

    def test_extra_field(self):
        d=doc(); d["required_pairs"][0]["extra"]=0; self.invalid(d)

    def test_unknown_claim(self):
        d=doc(); d["claims"]["extra"]=[]; self.invalid(d)

    def test_null_claim(self):
        d=doc(); d["claims"]=None; self.invalid(d)

    def test_duplicate_json_key(self):
        self.invalid(raw=b'{"schema_version":1,"schema_version":1}')

    def test_nan_float(self):
        self.invalid(raw=b'{"schema_version":NaN}')
        self.invalid(raw=b'{"schema_version":1.0}')

    def test_bad_utf8(self):
        self.invalid(raw=b'\xff')

    def test_deep_json(self):
        self.invalid(raw=b'['*2000+b']'*2000)

    def test_oversize(self):
        self.invalid(raw=b' '*((1<<20)+1))

    def test_nonregular(self):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory); f=d/"file"; f.write_text("{}")
            l=d/"link";l.symlink_to(f);q=d/"fifo";os.mkfifo(q)
            for p in (l,q,d):
                cp=subprocess.run([sys.executable,str(CLI),str(p)],capture_output=True,timeout=3)
                self.assertEqual(cp.returncode,3)

    def test_changed_before_open(self):
        with tempfile.TemporaryDirectory() as directory:
            f=Path(directory)/"file";f.write_text("{}"); orig=os.open
            def change(path,*args):
                f.write_text('{"new":1}')
                return orig(path,*args)
            with patch.object(helper.os,"open",change):
                with self.assertRaisesRegex(helper.Invalid,"before open"):helper.read_stable(f)

    def test_changed_during_read(self):
        with tempfile.TemporaryDirectory() as directory:
            f=Path(directory)/"file";f.write_text("{}");orig=os.read; modified=False
            def change(fd,n):
                nonlocal modified
                if not modified:
                    modified=True; f.write_text('{"new":1}')
                return orig(fd,n)
            with patch.object(helper.os,"read",change):
                with self.assertRaisesRegex(helper.Invalid,"during read"):helper.read_stable(f)

    def test_replaced_final_path(self):
        with tempfile.TemporaryDirectory() as directory:
            f=Path(directory)/"file";f.write_text("{}");g=Path(directory)/"new";g.write_text("{}");orig=os.read
            def change(fd,n):
                chunk=orig(fd,n)
                if not chunk:os.replace(g,f)
                return chunk
            with patch.object(helper.os,"read",change):
                with self.assertRaisesRegex(helper.Invalid,"during read"):helper.read_stable(f)


if __name__=="__main__":unittest.main()
