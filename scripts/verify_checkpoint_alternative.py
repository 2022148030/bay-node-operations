"""Cross-check the captured slot with independent public explorer responses."""
import concurrent.futures
import json
from pathlib import Path

from observe_hoodi import ROOT
from hoodi_http import http

latest=json.loads((ROOT/".local/hoodi/assignment1-latest.json").read_text())
run_id=latest["run"].split("/")[-1]
output=ROOT/"evidence/week01"/run_id
local=ROOT/".local/hoodi"/run_id
header=json.loads((output/"finalized-header.json").read_text())["data"]["header"]["message"]
slot=header["slot"]
expected=header["state_root"].removeprefix("0x").lower()
urls=[f"https://dora.hoodi.ethpandaops.io/api/v1/slot/{slot}",
      f"https://dora.hoodi.ethpandaops.io/slot/{slot}",
      f"https://light-hoodi.beaconcha.in/slot/{slot}",
      f"https://hoodi.beaconstate.ethstaker.cc/eth/v1/beacon/headers/{slot}",
      f"https://hoodi.beaconstate.ethstaker.cc/eth/v2/beacon/blocks/{slot}"]


def roots(obj):
    found=[]
    if isinstance(obj,dict):
        for k,v in obj.items():
            if k.lower().replace("_","")=="stateroot" and isinstance(v,str):
                found.append(v)
            found.extend(roots(v))
    elif isinstance(obj,list):
        for v in obj:
            found.extend(roots(v))
    return found


def probe(item):
    i,url=item
    response=http(url,timeout=15)
    (local/f"alternative-explorer-{i}.json").write_text(json.dumps(response,ensure_ascii=False,indent=2),encoding="utf-8")
    candidates=roots(response.get("json"))
    match=response.get("http_status")==200 and any(v.removeprefix("0x").lower()==expected for v in candidates)
    html_match=False
    if response.get("http_status")==200 and not candidates:
        # The slot page itself is the source; retain the response for inspection.
        body=response.get("body","")
        import re
        section=re.search(r"State\s*Root.{0,2500}",body,re.I|re.S)
        html_match=bool(section and expected in section.group(0).lower())
    result={"url":url,"http_status":response.get("http_status"),"error":response.get("error"),
            "state_roots":candidates,"match":bool(match or html_match),"html_state_root_match":html_match}
    print(json.dumps(result),flush=True)
    return result


with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    results=list(pool.map(probe,enumerate(urls)))
final={"slot":slot,"local_state_root":header["state_root"],"sources":results,
       "verified":any(r["match"] for r in results),"note":"Alternative sources; not the assigned hoodi.beaconcha.in page"}
(output/"checkpoint-alternative.json").write_text(json.dumps(final,indent=2),encoding="utf-8")
