"""Builds results.html, a page of charts, from the finished dbt tables.
 
Run from the project root, after `dbt build`:
    python src/report.py
 
It only reads from the database. Nothing is changed.
"""
import argparse
import sys
import webbrowser
from html import escape
from pathlib import Path
from string import Template
 
import pandas as pd
from sqlalchemy import text
 
from load import get_engine
 
OUTPUT = Path(__file__).resolve().parent.parent / 'results.html'
 
# These describe the donor's work status, not an industry, so they stay out of the bars
NOT_INDUSTRIES = ['Retired/Not Employed', 'Self-Employed']
UNCLASSIFIED = 'Unclassified'
 
TOP_INDUSTRIES = 8     # bars per race; the table below them lists every sector
MIN_TO_COMPARE = 100   # with fewer gifts than this, a race gets no takeaway line
 
PARTY_COLORS = {'Democrat': 'blue', 'Republican': 'red'}
OTHER_COLORS = ['aqua', 'violet', 'orange']
 
 
def find_schema(engine):
    # dbt puts its tables in whatever schema ~/.dbt/profiles.yml names
    query = text("""
        SELECT table_schema FROM information_schema.tables
        WHERE table_name IN ('mart_sector_totals', 'mart_candidate_summary')
        GROUP BY 1 HAVING count(*) = 2 ORDER BY 1
    """)
    with engine.connect() as conn:
        schemas = list(conn.execute(query).scalars())
    if not schemas:
        sys.exit("No results tables found. Run `dbt build` inside fec_dbt first.")
    if len(schemas) > 1:
        sys.exit(f"Results tables exist in several schemas: {', '.join(schemas)}.\n"
                 f"Pick one, for example: python src/report.py --schema {schemas[0]}")
    return schemas[0]
 
 
def read_results(engine, schema):
    with engine.connect() as conn:
        candidates = pd.read_sql(text(f'SELECT * FROM "{schema}".mart_candidate_summary'), conn)
        sectors = pd.read_sql(text(f'SELECT * FROM "{schema}".mart_sector_totals'), conn)
        raw = conn.execute(text("""
            SELECT count(*) AS n, min(contribution_receipt_amount)
                   FILTER (WHERE contribution_receipt_amount > 0) AS smallest
            FROM public.raw_contributions
        """)).one()
        latest = pd.read_sql(text("""
            SELECT race_id, candidate_id, max(contribution_receipt_date) AS latest
            FROM public.raw_contributions GROUP BY 1, 2
        """), conn)
    # reports reach the FEC data at different times, so each candidate shows their own end date
    candidates = candidates.merge(latest, on=['race_id', 'candidate_id'], how='left')
    candidates['total_raised'] = candidates['total_raised'].astype(float)
    sectors['total_amount'] = sectors['total_amount'].astype(float)
    return candidates, sectors, raw
 
 
def money(amount):
    sign = '-' if amount < 0 else ''
    amount = abs(amount)
    if amount >= 999_500:
        return f'{sign}${amount / 1_000_000:.1f}M'
    if amount >= 1_000:
        return f'{sign}${amount / 1_000:.0f}K'
    return f'{sign}${amount:.0f}'
 
 
def percent(share):
    return '<1%' if 0 < share < 0.01 else f'{share:.0%}'
 
 
def election_day(cycle):
    # the Tuesday after the first Monday in November
    first = pd.Timestamp(int(cycle), 11, 1)
    return first + pd.Timedelta(days=(7 - first.dayofweek) % 7 + 1)
 
 
def is_partial(race):
    # gifts that stop before election day mean later reports aren't in the data yet
    latest = pd.to_datetime(race['latest']).dropna()
    return bool((latest < election_day(race['cycle'].iloc[0])).any())
 
 
def race_order(race):
    # Senate before House, finished races before partial ones
    name = race['race_name'].iloc[0]
    return 'Senate' not in name, is_partial(race), name
 
 
def takeaway(candidates, shares, industries):
    # one sentence on the industry where the candidates' shares differ most
    if len(candidates) != 2 or not industries:
        return ''
    small = [c for c in candidates if c.num_contributions < MIN_TO_COMPARE]
    if small:
        counts = ' and '.join(f'{c.candidate_name} has {c.num_contributions}' for c in small)
        return f'Too few contributions to compare: {counts}.'
    gaps = shares.loc[industries, candidates[0].candidate_id] - shares.loc[industries, candidates[1].candidate_id]
    sector = gaps.abs().idxmax()
    high, low = candidates if gaps[sector] > 0 else candidates[::-1]
    return (f'Biggest difference: {sector} is {shares.at[sector, high.candidate_id]:.1%} of '
            f'{high.candidate_name}\'s money and {shares.at[sector, low.candidate_id]:.1%} of {low.candidate_name}\'s.')
 
 
def assign_colors(race):
    # party colors when each party appears once, otherwise a fixed order
    parties = race['party'].tolist()
    if len(set(parties)) == len(parties) and all(p in PARTY_COLORS for p in parties):
        return [PARTY_COLORS[p] for p in parties]
    return [OTHER_COLORS[i % len(OTHER_COLORS)] for i in range(len(parties))]
 
 
def candidate_card(c, amounts):
    party = f'<span class="muted">{escape(c.party)}</span>' if isinstance(c.party, str) else ''
    head = f'<h3><i class="{c.color}"></i>{escape(c.candidate_name)} {party}</h3>'
    if c.total_raised <= 0:
        return f'<div class="card">{head}<p class="muted">No contributions loaded.</p></div>'
 
    status = sum(amounts.get(s, 0) for s in NOT_INDUSTRIES)
    unknown = amounts.get(UNCLASSIFIED, 0)
    parts = [('Matched to an industry', c.total_raised - status - unknown, c.color),
             ('Retired, not employed or self-employed', status, 'gray'),
             ('Unclassified', unknown, 'pale')]
    strip = ''.join(f'<b class="{color}" style="flex-grow:{max(amount, 0):.0f}"></b>'
                    for _, amount, color in parts if amount > 0)
    legend = ''.join(f'<li><i class="{color}"></i>{label}<span>{percent(amount / c.total_raised)}</span></li>'
                     for label, amount, color in parts)
    return (f'<div class="card">{head}<p class="total">{money(c.total_raised)}</p>'
            f'<p class="muted">{c.num_contributions:,} contributions, latest {pd.Timestamp(c.latest):%b %d, %Y}</p>'
            f'<div class="strip">{strip}</div><ul>{legend}</ul></div>')
 
 
def race_section(race, sectors):
    race = race.sort_values('candidate_name').reset_index(drop=True)
    race['color'] = assign_colors(race)
    candidates = list(race.itertuples())
    rows = sectors[sectors['race_id'] == race['race_id'][0]]
    table = rows.pivot_table(index='sector', columns='candidate_id', values='total_amount',
                             aggfunc='sum', fill_value=0)
    table = table.reindex(columns=race['candidate_id'], fill_value=0)
    table = table.loc[table.sum(axis=1).sort_values(ascending=False).index]
    totals = race.set_index('candidate_id')['total_raised']
    shares = table / totals.where(totals > 0)
    shares = shares.fillna(0)
 
    industries = [s for s in table.index if s not in NOT_INDUSTRIES + [UNCLASSIFIED]]
    summary = takeaway(candidates, shares, industries)
    hidden = len(industries) - TOP_INDUSTRIES
    industries = industries[:TOP_INDUSTRIES]
    max_amount = max(table.loc[industries].to_numpy().max(initial=0), 1)
    max_share = max(shares.loc[industries].to_numpy().max(initial=0), 0.0001)
 
    bars = ''
    for sector in industries:
        group = ''
        for c in candidates:
            amount, share = table.at[sector, c.candidate_id], shares.at[sector, c.candidate_id]
            tip = (f'{c.candidate_name}, {sector}: ${amount:,.0f}, '
                   f'{percent(share)} of the money in this data')
            group += (f'<div class="bar" tabindex="0" data-tip="{escape(tip)}" aria-label="{escape(tip)}">'
                      f'<b class="{c.color}" style="--dollars:{max(amount, 0) / max_amount:.4f};'
                      f'--share:{max(share, 0) / max_share:.4f}"></b>'
                      f'<span class="dollars">{money(amount)}</span>'
                      f'<span class="share">{percent(share)}</span></div>')
        bars += f'<div class="row"><div class="name">{escape(sector)}</div><div>{group}</div></div>'
 
    legend = ''.join(f'<span><i class="{c.color}"></i>{escape(c.candidate_name)}</span>' for c in candidates)
    header = ''.join(f'<th>{escape(c.candidate_name)}</th><th>Share</th>' for c in candidates)
    body = ''.join(
        f'<tr><td>{escape(sector)}</td>' + ''.join(
            f'<td>${table.at[sector, c.candidate_id]:,.0f}</td><td>{percent(shares.at[sector, c.candidate_id])}</td>'
            for c in candidates) + '</tr>'
        for sector in table.index)
    cards = ''.join(candidate_card(c, table[c.candidate_id].to_dict()) for c in candidates)
    chart = (f'<h4>Money by industry</h4><div class="legend">{legend}</div>{bars}' if industries
             else '<p class="muted">No contributions matched an industry.</p>')
    if hidden > 0:
        chart += f'<p class="muted more">{hidden} smaller {"industry is" if hidden == 1 else "industries are"} in the table.</p>'
    intro = f'<p class="takeaway">{escape(summary)}</p>' if summary else ''
    if is_partial(race):
        intro += ('<p class="muted">Partial data: some reports were not in the FEC data yet, '
                  'so compare the dates before comparing totals.</p>')
    return (f'<section><h2>{escape(race["race_name"][0])}</h2>{intro}<div class="cards">{cards}</div>{chart}'
            f'<details><summary>All sectors as a table</summary><div class="scroll"><table>'
            f'<thead><tr><th>Sector</th>{header}</tr></thead><tbody>{body}</tbody></table></div></details></section>')
 
 
def build_page(candidates, sectors, raw):
    races = sorted((race for _, race in candidates.groupby('race_id')), key=race_order)
    sections = ''.join(race_section(race, sectors) for race in races)
    notes = [f'Built from {candidates["num_contributions"].sum():,} itemized individual contributions '
             f'to each candidate\'s main campaign committee. Only gifts of ${raw.smallest:,.0f} or more are included.',
             'Industries are guessed from the employer or occupation each donor reported, so some are wrong. '
             'These are not official campaign totals.']
    return PAGE.substitute(sections=sections, notes=''.join(f'<p class="muted">{n}</p>' for n in notes))
 
 
PAGE = Template("""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Campaign money by industry</title>
<style>
:root { color-scheme: light dark; --page: #fff; --text: #191919; --muted: #666; --line: #e4e4e4;
  --blue: #257de0; --red: #ec4647; --aqua: #00b894; --violet: #6a4ce2; --orange: #f47230;
  --gray: #8a8a8a; --pale: #d0d0d0; }
@media (prefers-color-scheme: dark) { :root { --page: #191919; --text: #efefef; --muted: #9c9c9c; --line: #363636;
  --blue: #338ced; --red: #eb6263; --aqua: #00a888; --violet: #9887ef; --orange: #e76624;
  --gray: #8a8a8a; --pale: #4c4c4c; } }
* { box-sizing: border-box; }
body { margin: 0 auto; max-width: 860px; padding: 40px 20px 80px; background: var(--page); color: var(--text);
  font: 15px/1.5 system-ui, sans-serif; }
h1 { font-size: 28px; line-height: 1.2; margin: 0 0 12px; }
h2 { font-size: 21px; margin: 0 0 8px; }
.takeaway { font-size: 16px; }
.cards { margin-top: 20px; }
.more { font-size: 14px; margin-top: 8px; }
h3 { font-size: 15px; margin: 0; }
h4 { font-size: 15px; margin: 32px 0 4px; }
p { margin: 0 0 4px; }
.muted { color: var(--muted); font-weight: 400; }
section { border-top: 1px solid var(--line); margin-top: 32px; padding-top: 28px; }
.blue { background: var(--blue); } .red { background: var(--red); } .aqua { background: var(--aqua); }
.violet { background: var(--violet); } .orange { background: var(--orange); }
.gray { background: var(--gray); } .pale { background: var(--pale); }
i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 8px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 32px; }
.total { font-size: 32px; font-weight: 600; line-height: 1.3; margin: 0; }
.strip { display: flex; gap: 2px; height: 8px; border-radius: 4px; overflow: hidden; margin: 14px 0 10px; }
.strip b { flex-basis: 0; }
ul { list-style: none; margin: 0; padding: 0; font-size: 14px; }
li span { float: right; font-variant-numeric: tabular-nums; }
.switch { margin-top: 20px; }
.switch button { font: inherit; font-size: 14px; padding: 6px 14px; border: 1px solid var(--line); background: none;
  color: var(--muted); border-radius: 6px; cursor: pointer; }
.switch button[aria-pressed=true] { color: var(--text); border-color: var(--text); }
.legend { display: flex; flex-wrap: wrap; gap: 4px 20px; font-size: 14px; margin-bottom: 14px; }
.row { display: grid; grid-template-columns: 190px 1fr; gap: 12px; align-items: center; padding: 5px 0; }
.name { text-align: right; font-size: 14px; }
.bar { display: flex; align-items: center; gap: 8px; height: 16px; font-size: 12px; }
.bar b { height: 12px; min-width: 1px; border-radius: 0 4px 4px 0; width: calc((100% - 60px) * var(--dollars)); }
.by-share .bar b { width: calc((100% - 60px) * var(--share)); }
.bar .share, .by-share .bar .dollars { display: none; }
.by-share .bar .share { display: inline; }
.bar:hover b, .bar:focus b { opacity: .75; }
details { margin-top: 20px; } summary { cursor: pointer; font-size: 14px; color: var(--muted); }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; margin-top: 12px; font-size: 14px; }
th, td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--line); font-variant-numeric: tabular-nums; }
th:first-child, td:first-child { text-align: left; }
#tip { position: fixed; pointer-events: none; background: var(--text); color: var(--page); font-size: 13px;
  padding: 6px 10px; border-radius: 6px; max-width: 280px; }
@media (max-width: 560px) { .row { grid-template-columns: 110px 1fr; } }
</style>
</head>
<body>
<h1>Campaign money by industry</h1>
$notes
<div class="switch">
  <button type="button" data-view="dollars" aria-pressed="true">Dollars</button>
  <button type="button" data-view="share" aria-pressed="false">Share of candidate's money</button>
</div>
$sections
<div id="tip" hidden></div>
<script>
const buttons = document.querySelectorAll('.switch button');
buttons.forEach(button => button.onclick = () => {
  document.body.classList.toggle('by-share', button.dataset.view === 'share');
  buttons.forEach(b => b.setAttribute('aria-pressed', b === button));
});
const tip = document.getElementById('tip');
function show(bar, x, y) {
  tip.textContent = bar.dataset.tip;
  tip.hidden = false;
  tip.style.left = Math.max(8, Math.min(x + 12, innerWidth - tip.offsetWidth - 8)) + 'px';
  tip.style.top = Math.min(y + 14, innerHeight - tip.offsetHeight - 8) + 'px';
}
document.querySelectorAll('.bar').forEach(bar => {
  bar.onmousemove = event => show(bar, event.clientX, event.clientY);
  bar.onfocus = () => { const box = bar.getBoundingClientRect(); show(bar, box.left, box.bottom); };
  bar.onmouseleave = bar.onblur = () => { tip.hidden = true; };
});
</script>
</body>
</html>
""")
 
 
def main():
    parser = argparse.ArgumentParser(description='Build results.html from the finished dbt tables.')
    parser.add_argument('--schema', help='schema dbt wrote to (found automatically if left out)')
    parser.add_argument('--no-open', action='store_true', help="don't open the page in a browser")
    args = parser.parse_args()
 
    engine = get_engine()
    schema = args.schema or find_schema(engine)
    candidates, sectors, raw = read_results(engine, schema)
 
    counted = int(candidates['num_contributions'].sum())
    if counted == 0:
        sys.exit("The results tables are empty. Run `dbt build` inside fec_dbt, then try again.")
    if counted != raw.n:
        print(f"Warning: {raw.n:,} contributions are loaded but the results cover {counted:,}. "
              f"Run `dbt build` inside fec_dbt again to update them.")
 
    OUTPUT.write_text(build_page(candidates, sectors, raw), encoding='utf-8')
    print(f"Wrote {OUTPUT} from schema {schema}")
    if not args.no_open:
        webbrowser.open(OUTPUT.as_uri())
 
 
if __name__ == '__main__':
    main()
 