"""Read-only mainland and regional metrics for the normal collection overview."""
from datetime import datetime, timedelta
import json

_KINDS = {'sg': 'formal_lead_admission', 'my': 'formal_lead_admission_my',
          'vn': 'formal_lead_admission_vn', 'cn': 'formal_lead_admission_cn'}


def aggregate(db, employee, visible, now):
    """Count the first admission date, never the most recent evidence update.

    Only the keys returned by the current authorized directory may contribute.
    The client receives counts and calendar dates, never identities or contact data.
    """
    days = {(now.date()-timedelta(days=i)).isoformat(): 0 for i in reversed(range(30))}
    identities = {country: set(keys) for country,keys in visible.items()}
    countries = {country: len(keys) for country,keys in identities.items()}
    result = dict(total=sum(countries.values()), countries=countries, partial=False, days=None)
    for country, keys in identities.items():
        if not keys:
            continue
        # SG membership is determined by the complete formal-directory generation.
        # The regional objects are additionally scoped to their issuing operator.
        rows = db.execute("""SELECT natural_key, created_at FROM objects
            WHERE kind=? AND natural_key IN (SELECT value FROM json_each(?))
            AND (?='sg' OR owner=?)""", (_KINDS[country],json.dumps(sorted(keys)),country,employee))
        seen = set()
        for key, stamp in rows:
            if key in seen or not isinstance(stamp,str):
                return result
            try:
                at = datetime.fromisoformat(stamp)
                if at.tzinfo is None or at > now:
                    return result
                date = at.astimezone(now.tzinfo).date().isoformat()
            except (ValueError, OverflowError):
                return result
            if date in days:
                days[date] += 1
            seen.add(key)
        if seen != keys:
            return result
    result['days'] = [dict(date=date,count=n) for date,n in days.items()]
    return result


def visible_counts(formal,principal,regional,*,trend=False):
    """Share list visibility with the workbench; keep its inexpensive response intact."""
    partial = dict(total=None,partial=True)
    sg_count = 0
    visible = {}
    generation = None
    if 'SG' in principal.countries:
        if trend:
            if formal.directory is None:
                return partial
            keys,generation = formal.directory.read(principal,lambda index,_:
                index.select(limit=index.size)[0] if index.complete else None)
            if keys is None:
                return partial
            visible['sg'] = keys
        else:
            sg = formal.workbench_counts(principal,complete_only=True)
            if sg.get('formal_counts_partial') or sg.get('directory_building') or sg.get('formal_leads') is None:
                return partial
            sg_count = sg['formal_leads']
    listings = regional()
    if not trend:
        return dict(total=sg_count+sum(len(rows) for rows in listings.values()),partial=False)
    for country,rows in listings.items():
        visible[country] = [row['enterprise_id'] for row in rows]
    with formal.management.connect() as db:
        result = aggregate(db,principal.employee_id,visible,datetime.now().astimezone())
    if generation is not None:
        formal.directory.check(principal,generation)
    return result
