#!/usr/bin/env python3
"""Preserve original OSM names; allow repeated-letter spelling variants in search."""
from pathlib import Path
import subprocess,sys
ROOT=Path(__file__).resolve().parent
p=ROOT/"geographic_search.py"
t=ROOT/"test_search_variants.py"
old=p.read_text()
test=r'''
import sqlite3,json
from geographic_search import search_rows
def test_halgurd_spelling():
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE geographic_peaks(region,osm_id,latitude,longitude,tags)")
    db.execute("CREATE TABLE geographic_places(region,osm_id,latitude,longitude,kind,names)")
    db.execute("INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",("iq",2486439408,36.7411141,44.8613873,json.dumps({"name:en":"Hallgurd mountain","name:ckb":"لووتکەی چیای هەڵگورد"})))
    result=search_rows(db,"Halgurd","iq","mountain","en",5)
    assert result[0]["properties"]["name"]=="Hallgurd mountain"
    assert result[0]["properties"]["osm_id"]=="2486439408"
    assert result[0]["properties"]["navigation_verified"] is False
    assert not search_rows(db,"Halgurd","ir","mountain","en",5)
'''
if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
anchor='            if rank==3 and needle!=kind:continue'
replacement='''            if rank==3 and len(needle)>=5 and needle.isascii() and needle.isalpha():
                import re
                folded=re.sub(r"([a-z])\\1+",r"\\1",needle)
                if any(folded==re.sub(r"([a-z])\\1+",r"\\1",word) for v in values for word in v.split()):
                    rank=3.5
            if rank==3 and needle!=kind:continue'''
if "rank=3.5" not in old:
    if old.count(anchor)!=1 or t.exists():raise SystemExit("Unexpected source")
    try:
        p.write_text(old.replace(anchor,replacement))
        t.write_text(test)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        p.write_text(old);t.unlink(missing_ok=True);raise
else:
    subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
print("SEARCH VARIANT BUILD PASS — restart preview to activate")
