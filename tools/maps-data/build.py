"""Build an auditable national OS Open Names generation. All CSV records retained."""
import argparse, collections, csv, hashlib, io, json, math, pathlib, shutil, tempfile, urllib.request, zipfile
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from pyproj import Transformer

URL = "https://api.os.uk/downloads/v1/products/OpenNames/downloads?area=GB&format=CSV&redirect"
LIMIT = 90_000_000
CAP = 500_000_000
ATTR = "Contains OS data © Crown copyright and database right 2026"
SETTLEMENTS = {"city":0,"town":1,"village":2,"hamlet":2,"other settlement":2,"suburban area":2}
ROADS = {"named road":2,"numbered road":2}
def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def info(p, root):
    n=p.stat().st_size
    if n>=LIMIT: raise ValueError(f"File limit: {p}: {n}")
    return {"path":p.relative_to(root).as_posix(),"bytes":n,"sha256":sha(p)}
def dump(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":"),allow_nan=False),encoding="utf-8")
def tier(kind):
    return (SETTLEMENTS|ROADS).get(kind.casefold())
def build(source, out, national=True):
    if out.exists(): raise ValueError("Output already exists")
    out.mkdir(parents=True)
    transform=Transformer.from_crs(27700,4326,always_xy=True)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(source) as z:
        members=sorted(n for n in z.namelist() if "/data/" in ("/"+n.lower()) and n.lower().endswith(".csv"))
        headers=[n for n in z.namelist() if "header" in n.lower() and n.lower().endswith(".csv")]
        if len(headers)!=1 or not members or (national and len(members)<800): raise ValueError(f"Unexpected national archive: {len(members)} files, {headers}")
        with z.open(headers[0]) as f: header=next(csv.reader(io.TextIOWrapper(f,encoding="utf-8-sig")))
        header=[x.strip().lower() for x in header]
        required={"id","name1","name2","type","local_type","geometry_x","geometry_y"}
        if not required.issubset(header) or len(set(header))!=len(header): raise ValueError(f"Bad header {header}")
        conn=duckdb.connect(str(pathlib.Path(tmp)/"stage.duckdb"))
        conn.execute("SET memory_limit='2GB'")
        schema=pa.schema([(c,pa.string()) for c in header]+[("lat",pa.float64()),("lon",pa.float64()),("cell_i",pa.int32()),("cell_j",pa.int32()),("source_member",pa.string())])
        counts=collections.Counter(); total=0
        def insert(rows):
            if not rows:return
            t=pa.Table.from_pylist(rows,schema=schema)
            conn.register("batch",t)
            conn.execute("INSERT INTO names SELECT * FROM batch")
            conn.unregister("batch")
        empty=pa.Table.from_pylist([],schema=schema)
        conn.register("empty",empty);conn.execute("CREATE TABLE names AS SELECT * FROM empty");conn.unregister("empty")
        for member in members:
            batch=[]
            with z.open(member) as f:
                for row in csv.reader(io.TextIOWrapper(f,encoding="utf-8-sig")):
                    if len(row)!=len(header): raise ValueError(f"Malformed row {member}")
                    r=dict(zip(header,row)); x,y=float(r["geometry_x"]),float(r["geometry_y"])
                    lon,lat=transform.transform(x,y,errcheck=True)
                    if not (-10<=lon<=3 and 49<=lat<=62 and r["id"] and r["name1"]): raise ValueError(f"Invalid record {member}: {r['id']}")
                    r.update(lat=lat,lon=lon,cell_i=math.floor(x/10000),cell_j=math.floor(y/10000),source_member=member)
                    batch.append(r); counts[r["local_type"]]+=1;total+=1
                    if len(batch)>=20000:insert(batch);batch=[]
                insert(batch)
        n,unique=conn.execute("SELECT count(*),count(DISTINCT id) FROM names").fetchone()
        if n!=total or unique!=n or (national and n<2_000_000): raise ValueError(f"National completeness/uniqueness gate: {n}, {unique}, {total}")
        cells=[]; settlements=[]; recovered=0
        for i,j in conn.execute("SELECT DISTINCT cell_i,cell_j FROM names ORDER BY 1,2").fetchall():
            table=conn.execute("SELECT * FROM names WHERE cell_i=? AND cell_j=? ORDER BY id",[i,j]).fetch_arrow_table()
            p=out/"cells"/f"{i}_{j}.parquet";p.parent.mkdir(exist_ok=True)
            pq.write_table(table,p,compression="zstd")
            if not pq.read_table(p).equals(table): raise ValueError(f"Parquet readback {p}")
            rows=[]; lon=[];lat=[]
            for r in table.select(["id","name1","local_type","lat","lon"]).to_pylist():
                lon.append(r["lon"]);lat.append(r["lat"]); k=tier(r["local_type"])
                if k is None:continue
                item=[r["name1"],round(r["lat"],6),round(r["lon"],6),k,r["id"]]
                if k<2:settlements.append(item)
                else:rows.append(item)
            q=out/"cells"/f"{i}_{j}.json";dump(q,rows)
            if json.loads(q.read_text(encoding="utf-8"))!=rows:raise ValueError(f"JSON readback {q}")
            cells.append({"i":i,"j":j,"count":len(table),"labels":len(rows),"bbox":[min(lon),min(lat),max(lon),max(lat)],"parquet":info(p,out),"json":info(q,out)})
            recovered+=len(table)
        if recovered!=total:raise ValueError("Partition count mismatch")
        s=out/"settlements.json";dump(s,sorted(settlements,key=lambda r:(r[3],r[0],r[4])))
        files=[c[f] for c in cells for f in ("parquet","json")]+[info(s,out)]
        size=sum(x["bytes"] for x in files)
        manifest={"schema":1,"source":URL,"source_sha256":sha(source),"source_bytes":source.stat().st_size,"source_csv_files":len(members),"national":national,"record_count":total,"type_counts":dict(sorted(counts.items())),"crs":"EPSG:27700","cell_size_m":10000,"label_crs":"EPSG:4326","attribution":ATTR,"cells":cells,"settlements":info(s,out),"settlement_count":len(settlements),"parquet_bytes":sum(c["parquet"]["bytes"] for c in cells),"json_bytes":sum(c["json"]["bytes"] for c in cells)+s.stat().st_size,"payload_bytes":size,"federation_required":size>CAP}
        dump(out/"manifest.json",manifest)
        info(out/"manifest.json",out)
        print(json.dumps({k:v for k,v in manifest.items() if k!="cells"},ensure_ascii=False,indent=2))
        if size>CAP:print("Publication blocked: partition generation across repositories before release.")
        conn.close()
        return manifest
def main():
    p=argparse.ArgumentParser();p.add_argument("--zip",type=pathlib.Path);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
    if a.zip:build(a.zip,a.out)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            z=pathlib.Path(tmp)/"os.zip"
            with urllib.request.urlopen(URL,timeout=180) as r,z.open("wb") as f:shutil.copyfileobj(r,f)
            build(z,a.out)
if __name__=="__main__":main()
