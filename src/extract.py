import pandas as pd
import csv
import requests
import os
from dotenv import load_dotenv
 
 
load_dotenv()
api_key = os.getenv('FEC_API_KEY')
import time
 
MIN_AMOUNT = 1000
 
def get_with_retry(url, params, max_attempts=5):
    for attempt in range(max_attempts):
        try:
            response = requests.get(url, params=params, timeout=180)
            if response.status_code == 200:
                return response
            elif response.status_code == 429:
                wait = int(response.headers.get("Retry-After", 60))
                print(f"rate limited, waiting {wait} seconds")
                time.sleep(wait)
                continue
            else:
                print(f"got {response.status_code}, retrying ({attempt + 1}/{max_attempts})...")
        except requests.exceptions.RequestException as e:
            print(f"request failed ({e}), retrying ({attempt + 1}/{max_attempts})...")
        time.sleep(3)
    raise Exception(f"failed after {max_attempts} attempts")
 
def read_races(path='fec_dbt/seeds/races.csv'):
    with open(path) as f:
        reader = csv.DictReader(f)
        return list(reader)
 
def get_committee_ids(candidate_id, cycle):
    # designation P = principal campaign committee. The history endpoint gives each
    # committee's designation during that cycle, not its designation today.
    response = get_with_retry(
        f'https://api.open.fec.gov/v1/candidate/{candidate_id}/committees/history/{cycle}/',
        {'api_key': api_key, 'designation': 'P', 'election_full': 'false'})
    committee_ids = [c['committee_id'] for c in response.json()['results']]
    if not committee_ids:
        raise Exception(f"no principal campaign committee found for {candidate_id} in {cycle}")
    return committee_ids
 
def extract_contributions(candidate_id, cycle):
    cycle = int(cycle)
    all_results = []
    for committee_id in get_committee_ids(candidate_id, cycle):
        print(f"Pulling committee {committee_id} for {candidate_id}...")
        all_results.extend(extract_committee_contributions(committee_id, cycle))
    return all_results
 
def extract_committee_contributions(committee_id, cycle):
    all_results = []
    failed_windows = []
 
 
    date_windows = []
    for year in [cycle - 1, cycle]:
        for month in range(1, 13):
            start = f"{year}-{month:02d}-01"
            if month == 12:
                end = f"{year}-12-31"
            else:
                next_month = f"{year}-{month+1:02d}-01"
                end = (pd.Timestamp(next_month) - pd.Timedelta(days=1)).strftime('%Y-%m-%d')
            date_windows.append((start, end))
 
    for min_date, max_date in date_windows:
        print(f"Pulling window {min_date} to {max_date}...")
        last_index = None
        last_date = None
 
        while True:
            params = {
                'committee_id': committee_id,
                'two_year_transaction_period': cycle,
                'min_date': min_date,
                'max_date': max_date,
                'api_key': api_key,
                'per_page': 100,
                # the FEC's own filter against double-reported money: keeps donors who
                # gave through joint fundraisers, drops the matching lump-sum transfers
                'is_individual': 'true',
            }
            if MIN_AMOUNT is not None:
                params['min_amount'] = MIN_AMOUNT
            if last_index:
                params['last_index'] = last_index
                params['last_contribution_receipt_date'] = last_date
 
            try:
                response = get_with_retry("https://api.open.fec.gov/v1/schedules/schedule_a/", params, max_attempts=5)
            except Exception as e:
                print(f"Window {min_date}-{max_date} failed after retries, skipping rest of this window: {e}")
                failed_windows.append((min_date, max_date)) # shows the failed windows 
                break
 
            data = response.json()
            results = data['results']
            if not results:
                break
            all_results.extend(results)
            print(f"total contributions so far: {len(all_results)}")
            pagination = data['pagination']['last_indexes']
            last_index = pagination['last_index']
            last_date = pagination['last_contribution_receipt_date']
    if failed_windows:
        # don't hand back a partial candidate: it would be saved and then look finished
        raise Exception(f"{len(failed_windows)} date windows failed for {committee_id}: {failed_windows}")
    print(f"complete, {len(all_results)} contributions")
    return all_results
 
def extract_race_candidate(row):
    # row is one line of races.csv
    contributions = extract_contributions(row['candidate_id'], row['cycle'])
    for contribution in contributions:
        contribution['race_id'] = row['race_id']
        contribution['candidate_id'] = row['candidate_id']
    return contributions
 
def extract_all():
    # yields one candidate at a time so each can be saved before the next starts
    for row in read_races():
        yield extract_race_candidate(row)
 
 
if __name__ == '__main__':
    results = extract_contributions('S2GA00225', '2022')  
    print(f"Total contributions pulled : {len(results)}")
    print(results[0])
 