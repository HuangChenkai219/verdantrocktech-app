"""MY-LEAD-SOURCE-01: one-off offline, aggregate-only directory quality check.

Feed the reviewed public sample as JSON on stdin, from the repo root. No HTTP,
credentials, raw row output, disk input of contacts, provider or business writes.
"""
from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path
import re
import sqlite3
import sys
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "src"))
from verdantrock_leads.cleaning import normalize_name, normalize_match_text
from verdantrock_leads.enrichment.contacts import parse_phone, parse_email
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.search_planning.catalog import load_catalog

AS_OF = date(2026, 12, 15)


def identity(name):
    return normalize_name(normalize_match_text(name.replace("Sendirian Berhad", "Sdn Bhd")))


def valid_phone(raw):
    raw = re.sub(r"[\s()–—.-]", "", raw)
    if re.fullmatch(r"60[0-9]{8,10}", raw):
        raw = "+" + raw
    elif re.fullmatch(r"1[0-9]{8,9}", raw):
        raw = "+60" + raw
    value = parse_phone(raw, "MY")
    return bool(value.normalized and value.plan_valid and value.normalized.startswith("+60"))


def measure(rows):
    seen = {}
    for record in rows:
        token = record["id"]
        if token in seen:
            raise ValueError("duplicate source key")
        seen[token] = record
        record["identity"] = identity(record["name"])
        record["phone_ok"] = any(valid_phone(s) for s in record["tels"] if s)
        record["email_ok"] = bool(parse_email(record.get("email") or "").normalized)
        record["contact"] = record["phone_ok"] or record["email_ok"]
        record["complete"] = bool(record["contact"] and record["identity"] and
                                  record["address"] and record["kind"] and
                                  record["business"] and record["category"] != "review")
        if record["cluster"] == "MH":
            if record["country"].upper() != "MALAYSIA" or record["role"] != "Manufacturer":
                raise ValueError("check manufacturing country and ownership")
            if datetime.strptime(record["expiry"], "%d-%m-%Y").date() < AS_OF:
                raise ValueError("expired product")
    stats = {}
    for cluster in sorted({r["cluster"] for r in rows}):
        part = [r for r in rows if r["cluster"] == cluster]
        stats[cluster] = dict(rows=len(part), unique=len({r["identity"] for r in part}),
                              complete_unique=len({r["identity"] for r in part if r["complete"]}),
                              **{k: sum(bool(r[k]) for r in part)
                                 for k in ("phone_ok", "email_ok", "contact", "complete")})
    qualified = [r for r in rows if r["cluster"] in ("MH", "Web") and r["complete"]]
    winners = {r["identity"]: r for r in qualified}
    stats["primary"] = dict(unique=len(winners), rows=len(qualified), repeated=len(qualified)-len(winners),
                            phone=len({r["identity"] for r in qualified if r["phone_ok"]}),
                            email_seen=len({r["identity"] for r in qualified if r["email_ok"]}),
                            segments=dict(Counter(r["category"] for r in winners.values())))
    stats["incomplete_ids"] = [r["id"] for r in rows if not r["complete"]]
    stats["all_observed_complete_unique_including_historical"] = len({r["identity"] for r in rows if r["complete"]})
    # Match names only in memory. Never copy ODbL attributes into the lead store.
    overlaps = set()
    for db, sql in [
        ("leads", "SELECT company_name FROM companies WHERE country_code='MY'"),
        ("osm_leads", """SELECT json_extract(content_json,'$.company_name') FROM osm_records
                         WHERE json_extract(content_json,'$.country_code')='MY'""")]:
        uri = Path("data", db+".sqlite3").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as con:
            old = [identity(x[0]) for x in con.execute(sql) if x[0]]
        hits = set(old).intersection(winners)
        overlaps.update(hits)
        # Substrings are screening hints only. Shared brands are not grounds for a merger.
        near = {k for k in winners if any((" "+k+" ") in (" "+v+" ") or
                (" "+v+" ") in (" "+k+" ") for v in old if v)}
        stats[db] = dict(named=len(old), distinct=len(set(old)), exact=len(hits),
                         contained_or_equal=len(near), new_by_exact_name=len(winners)-len(hits))
    stats["primary"].update(matched_any_local_name=len(overlaps),
                            new_by_name=len(set(winners)-overlaps))
    router = CountrySourceRouter("config", Path("data/leads.sqlite3"))
    stats["my_catalog_areas"] = [a.name for a in load_catalog("config").areas if a.country_code=="MY"]
    stats["my_router_regions"] = [k for k,v in router.config.regions.items() if v.country_code=="MY"]
    return stats


if __name__ == "__main__":
    print(json.dumps(measure(json.load(sys.stdin.buffer)), ensure_ascii=False, indent=2))
