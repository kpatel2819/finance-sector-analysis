
import argparse
import sys
 
from sqlalchemy import text
 
from extract import MIN_AMOUNT, extract_race_candidate, read_races
from load import get_engine, load_contributions
 
 
def read_loaded(engine):
    with engine.connect() as conn:
        loaded = conn.execute(text("SELECT DISTINCT race_id, candidate_id FROM raw_contributions")).all()
        smallest = conn.execute(text("""
            SELECT min(contribution_receipt_amount) FROM raw_contributions
            WHERE contribution_receipt_amount > 0
        """)).scalar()
    return {tuple(row) for row in loaded}, smallest
 
 
def check_min_amount(smallest):
    if smallest is None:
        return
    if MIN_AMOUNT is not None and smallest < MIN_AMOUNT:
        sys.exit(f"Stopped: loaded races include gifts as small as ${smallest:,.2f}, but MIN_AMOUNT in "
                 f"extract.py is {MIN_AMOUNT}.\nNew races wouldn't be comparable. Set MIN_AMOUNT to match "
                 f"the loaded data (None = every size).")
    if MIN_AMOUNT is None and smallest >= 200:
        sys.exit(f"Stopped: the smallest gift loaded is ${smallest:,.2f}, so earlier races look filtered, "
                 f"but MIN_AMOUNT in extract.py is None.\nSet it to the minimum used before.")
 
 
def run_pipeline(refresh=()):
    races = read_races()
    unknown = set(refresh) - {row['race_id'] for row in races}
    if unknown:
        sys.exit(f"Not in races.csv: {', '.join(sorted(unknown))}")
 
    engine = get_engine()
    loaded, smallest = read_loaded(engine)
    check_min_amount(smallest)
 
    failed = []
    for row in races:
        if refresh and row['race_id'] not in refresh:
            continue
        if not refresh and (row['race_id'], row['candidate_id']) in loaded:
            print(f"{row['candidate_name']} ({row['race_name']}) is already loaded, skipping")
            continue
        print(f"--- {row['candidate_name']} ({row['race_name']})")
        try:
            contributions = extract_race_candidate(row)
        except Exception as e:
            print(f"nothing saved for {row['candidate_name']}: {e}")
            failed.append(row['candidate_name'])
            continue
        load_contributions(contributions, engine, replace=bool(refresh))
 
    if failed:
        sys.exit(f"Not finished: {', '.join(failed)}. Run the same command again to retry.")
    print("pipeline complete")
 
 
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh', nargs='+', default=[], metavar='RACE_ID')
    run_pipeline(parser.parse_args().refresh)
 