#!/usr/bin/env python3
"""Read-only exact audit of explicit factor-level pair coverage."""
import argparse
from itertools import combinations
import json
import os
import re
import stat
import sys

MAX_BYTES=1<<20
ID=re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,95}")
LEVEL=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}")
PAIR_FIELDS=("left_factor","left_level","right_factor","right_level")
CLAIMS=("covered_required_pairs","missing_required_pairs","observed_forbidden_pairs")
EXIT={"PASS":0,"FAIL":1,"REVIEW":2}


class Invalid(ValueError):
    pass


def fingerprint(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def read_stable(path):
    if os.name!="posix" or not hasattr(os,"O_NOFOLLOW") or not hasattr(os,"O_NONBLOCK"):
        raise Invalid("POSIX no-follow/nonblocking read required")
    before=os.lstat(path)
    if not stat.S_ISREG(before.st_mode) or before.st_size>MAX_BYTES:
        raise Invalid("not a bounded regular file")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        opened=os.fstat(fd)
        if fingerprint(before)!=fingerprint(opened):
            raise Invalid("file changed before open")
        chunks=[]
        remaining=MAX_BYTES+1
        while remaining:
            chunk=os.read(fd,min(remaining,65536))
            if not chunk:
                break
            chunks.append(chunk)
            remaining-=len(chunk)
        raw=b"".join(chunks)
        after=os.fstat(fd)
        final=os.lstat(path)
        if (fingerprint(opened)!=fingerprint(after) or
                fingerprint(after)!=fingerprint(final) or len(raw)!=opened.st_size):
            raise Invalid("file changed during read")
        if len(raw)>MAX_BYTES:
            raise Invalid("oversized input")
        return raw
    finally:
        os.close(fd)


def unique_pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise Invalid(f"duplicate JSON key: {k!r}")
        result[k]=v
    return result


def integer(s):
    if len(s.lstrip("-"))>6:
        raise Invalid("oversized integer token")
    return int(s)


def forbidden(s):
    raise Invalid(f"unsupported JSON number: {s[:32]!r}")


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs,
                          parse_int=integer,parse_float=forbidden,parse_constant=forbidden)
    except (UnicodeError,json.JSONDecodeError,RecursionError) as exc:
        raise Invalid("invalid UTF-8/JSON") from exc


def exact(obj,required,optional=()):
    if type(obj) is not dict or not set(required)<=obj.keys()<=set(required)|set(optional):
        raise Invalid("object fields do not match schema")


def identifier(s,pattern=ID):
    if type(s) is not str or not pattern.fullmatch(s):
        raise Invalid("invalid identifier")
    return s


def domains(value):
    if type(value) is not dict or not 2<=len(value)<=16:
        raise Invalid("factors must contain 2–16 domains")
    out={}
    for name,levels in value.items():
        identifier(name)
        if type(levels) is not list or not 1<=len(levels)<=32:
            raise Invalid("factor must contain 1–32 levels")
        domain={identifier(v,LEVEL) for v in levels}
        if len(domain)!=len(levels):
            raise Invalid("duplicate level identifier")
        out[name]=domain
    return out


def pairs(value,factors):
    if type(value) is not list or len(value)>8192:
        raise Invalid("expected bounded pair array")
    out=set()
    for pair in value:
        exact(pair,PAIR_FIELDS)
        a,b=identifier(pair["left_factor"]),identifier(pair["right_factor"])
        x,y=identifier(pair["left_level"],LEVEL),identifier(pair["right_level"],LEVEL)
        if a==b or a not in factors or b not in factors or x not in factors[a] or y not in factors[b]:
            raise Invalid("pair outside factor domain or same factor")
        canonical=(a,x,b,y) if a<b else (b,y,a,x)
        if canonical in out:
            raise Invalid("duplicate pair")
        out.add(canonical)
    return out


def pair_object(pair):
    return dict(zip(PAIR_FIELDS,pair))


def pair_list(values):
    return [pair_object(v) for v in sorted(values)]


def audit(document):
    exact(document,("schema_version","factors","required_pairs","forbidden_pairs","observed_rows"),("claims",))
    if type(document["schema_version"]) is not int or document["schema_version"]!=1:
        raise Invalid("schema_version must be integer 1")
    factors=domains(document["factors"])
    required=pairs(document["required_pairs"],factors)
    forbidden_pairs=pairs(document["forbidden_pairs"],factors)
    if not required and not forbidden_pairs:
        raise Invalid("at least one explicit pair declaration required")
    if required&forbidden_pairs:
        raise Invalid("required and forbidden declarations overlap")
    rows=document["observed_rows"]
    if type(rows) is not list or len(rows)>512:
        raise Invalid("expected bounded observed row array")
    claims=document.get("claims",{})
    exact(claims,(),CLAIMS)
    parsed_claims={k:pairs(v,factors) for k,v in claims.items()}
    observed=set()
    witness={}
    seen=set()
    for row in rows:
        exact(row,("id","levels"))
        name=identifier(row["id"])
        if name in seen:
            raise Invalid("duplicate observed row id")
        seen.add(name)
        levels=row["levels"]
        exact(levels,tuple(factors))
        for factor,level in levels.items():
            if identifier(level,LEVEL) not in factors[factor]:
                raise Invalid("observed level outside domain")
        for a,b in combinations(sorted(factors),2):
            pair=(a,levels[a],b,levels[b])
            observed.add(pair)
            if pair in forbidden_pairs:
                witness.setdefault(pair,[]).append(name)
    results=dict(covered_required_pairs=required&observed,
                 missing_required_pairs=required-observed,
                 observed_forbidden_pairs=forbidden_pairs&observed)
    missing=[k for k in CLAIMS if k not in parsed_claims]
    contradictions=[dict(field=k,claimed=pair_list(parsed_claims[k]),observed=pair_list(results[k]))
                    for k in CLAIMS if k in parsed_claims and parsed_claims[k]!=results[k]]
    fail=bool(results["missing_required_pairs"] or results["observed_forbidden_pairs"] or contradictions)
    status="FAIL" if fail else "REVIEW" if not rows or missing else "PASS"
    return dict(schema_version=1,status=status,**{k:pair_list(v) for k,v in results.items()},
                forbidden_evidence=[dict(pair=pair_object(p),row_ids=sorted(witness[p])) for p in sorted(witness)],
                observed_row_count=len(rows),distinct_observed_pair_count=len(observed),
                unclassified_observed_pair_count=len(observed-required-forbidden_pairs),
                missing_claims=missing,contradictions=contradictions)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence")
    args=parser.parse_args()
    try:
        out=audit(decode(read_stable(args.evidence)))
    except (Invalid,OSError) as exc:
        print(json.dumps({"status":"INVALID","error":str(exc)},sort_keys=True))
        return 3
    print(json.dumps(out,sort_keys=True,indent=2))
    return EXIT[out["status"]]


if __name__=="__main__":
    sys.exit(main())
